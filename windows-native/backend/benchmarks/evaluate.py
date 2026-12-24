"""Benchmark: A (single prompt) vs B (multi-agent + self-test debugging) vs C (full ReproForge).

    python -m benchmarks.evaluate [--papers adam,focal_loss,attention] [--scenarios clean,fault] [--reps 2]

Every number is produced by executing code in the sandbox. Nothing is hand-entered. Read the "interpretation" block
written into the results file: with the offline reference provider the comparison validates pipeline MECHANICS, not
language-model capability.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import statistics
import sys
import time
from pathlib import Path

from .common import DEV_PAPERS, HELDOUT_PAPERS, HERE, RESULTS, evaluate_with_reference, save_json, setup_isolated_storage

STORAGE = setup_isolated_storage()  # before importing app

from app.config import get_settings  # noqa: E402
from app.database.repositories import ProjectRepo, RecordRepo, RunRepo  # noqa: E402
from app.database.session import init_db, session_scope  # noqa: E402
from app.orchestration.graph import RunExecutor  # noqa: E402
from app.agents.verification import VerificationAgent  # noqa: E402
from app.schemas.test_result import TestSpec  # noqa: E402
from app.services import version_manager as vm  # noqa: E402
from app.services.llm_client import make_llm  # noqa: E402
from app.services.sandbox import DockerSandbox  # noqa: E402
from app.services.test_runner import parse_junit  # noqa: E402
from app.utils.storage import paper_path  # noqa: E402

from . import baseline  # noqa: E402
from .seeded_bugs import BUGS, apply_bug  # noqa: E402

BUDGET = {"max_runtime_seconds": 600, "max_repair_iterations": 3, "max_experiments": 5, "max_tokens": 50000, "objective": None}


def run_c(algo: str, budget: dict | None = None) -> dict:
    pdf = (HERE / "papers" / f"{algo}.pdf").read_bytes()
    with session_scope() as db:
        p = ProjectRepo(db).create(f"bench-{algo}", None)
        ProjectRepo(db).touch(p, paper_filename=f"{algo}.pdf", status="paper_uploaded")
        run = RunRepo(db).create(p.id, {**BUDGET, **(budget or {})})
        pid, rid = p.id, run.id
    paper_path(pid).write_bytes(pdf)
    t0 = time.time()
    status = RunExecutor(rid).execute()
    wall = time.time() - t0
    with session_scope() as db:
        rr = RecordRepo(db)
        run = RunRepo(db).get(rid)
        data = dict(status=status, usage=dict(run.usage or {}), error=run.error, provider=run.provider,
                    claims=rr.list(rid, "claim"), tests=rr.list(rid, "test"), experiments=rr.list(rid, "experiment"),
                    specs=rr.list(rid, "test_spec"), mutation=rr.get(rid, "mutation", "mutation"),
                    assumptions=rr.list(rid, "assumption"))
    if status == "failed" and data["provider"] == "gemini":
        code = (data.get("error") or {}).get("code", "UNKNOWN")
        raise RuntimeError(f"Gemini run {rid} failed ({code}). Stopping benchmark.")
    files = vm.latest_files(rid)
    data["sources"] = {p: v.content for p, v in files.items() if v.role == "source"}
    data["test_files"] = {p: v.content for p, v in files.items() if v.role == "test"}
    data["run_id"], data["wall_seconds"] = rid, wall
    return data


def sha_sources(src: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(src, sort_keys=True).encode()).hexdigest()[:16]


def ground_truth_bugs(sb, algo: str) -> list[dict]:
    """A seeded bug counts only if the reference tests (independent ground truth) can detect it."""
    out = []
    for bid, desc, _ in BUGS[algo][1]:
        src = apply_bug(algo, bid)
        ref = evaluate_with_reference(sb, algo, src)
        out.append({"id": bid, "description": desc, "source": src, "ref_failed": ref["failed_tests"],
                    "ground_truth_detectable": bool(ref["failed_tests"]) or not ref["executable"]})
    return out


def c_detects(sb, algo: str, c: dict, src: dict[str, str]) -> tuple[bool, int, int]:
    """Run condition C's frozen independent tests against an implementation; return (detected, failed, claims_not_supported)."""
    files = {p: x.encode() for p, x in src.items()}
    files.update({p: x.encode() for p, x in c["test_files"].items()})
    r = sb.execute(files, "pytest", {"paths": ["tests"]}, timeout=90)
    if "junit.xml" not in r.files:
        raise RuntimeError("Missing JUnit evidence. Cannot score a seeded defect.")
    specs = [TestSpec(**s) for s in c["specs"]]
    results, collection_error = parse_junit(r.files["junit.xml"], specs)
    if collection_error or not any(t.status in ("passed", "failed") for t in results):
        raise RuntimeError("Incomplete independent tests. Cannot score a seeded defect.")
    failed = sum(t.status == "failed" for t in results)
    verdicts = VerificationAgent.compute_verdicts([dict(x) for x in c["claims"]], [t.model_dump() for t in results], [], False)
    return failed > 0, failed, sum(v["verdict"] != "supported" for v in verdicts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default=",".join(DEV_PAPERS))
    ap.add_argument("--scenarios", default="clean,fault")
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--skip-bugs", action="store_true")
    a = ap.parse_args()
    papers, scenarios = a.papers.split(","), a.scenarios.split(",")
    s = get_settings()
    init_db()
    sb = DockerSandbox(s)
    if not sb.check().get("available"):
        print("Docker sandbox unavailable; benchmark cannot run", file=sys.stderr)
        return 2
    provider = make_llm(s).provider
    out: dict = {"provider": provider, "model": make_llm(s).model, "date": time.strftime("%Y-%m-%d"), "budget": BUDGET,
                 "interpretation": INTERPRETATION[provider], "scenarios": {}, "heldout": {}, "bug_detection": {}, "repeatability": {}}

    for scen in scenarios:
        s.offline_fault_injection = scen == "fault"
        rows = {}
        for algo in papers:
            pdf = (HERE / "papers" / f"{algo}.pdf").read_bytes()
            row = {}
            llm_a = make_llm(s)
            t0 = time.time()
            src_a, meta_a = baseline.condition_a(llm_a, pdf)
            ev_a = evaluate_with_reference(sb, algo, src_a)
            row["A_single_prompt"] = {**ev_a, "seconds": round(time.time() - t0, 2), "llm_calls": llm_a.usage.calls,
                                      "tokens": llm_a.usage.total, "claim_verification_rate": None}
            llm_b = make_llm(s)
            t0 = time.time()
            src_b, meta_b = baseline.condition_b(llm_b, sb, pdf)
            ev_b = evaluate_with_reference(sb, algo, src_b)
            row["B_multi_agent_debug"] = {**ev_b, "seconds": round(time.time() - t0, 2), "llm_calls": llm_b.usage.calls,
                                          "tokens": llm_b.usage.total, "repairs": meta_b["repairs"],
                                          "self_tests_pass": meta_b["self_tests_pass"], "claim_verification_rate": None}
            c = run_c(algo)
            ev_c = evaluate_with_reference(sb, algo, c["sources"]) if c["sources"] else {"executable": False, "passed": 0, "total": 0, "pass_rate": 0.0, "failed_tests": []}
            n_claims = len(c["claims"])
            verified = sum(x["verdict"] == "supported" for x in c["claims"])
            own_ran = [t for t in c["tests"] if t["status"] in ("passed", "failed")]
            row["C_reproforge"] = {**ev_c, "seconds": round(c["wall_seconds"], 2), "llm_calls": c["usage"].get("llm_calls"),
                                   "tokens": c["usage"].get("tokens"), "repairs": c["usage"].get("repair_iterations"),
                                   "status": c["status"], "claims": n_claims, "claims_supported": verified,
                                   "claim_verification_rate": (verified / n_claims) if n_claims else None,
                                   "own_independent_test_pass_rate": (sum(t["status"] == "passed" for t in own_ran) / len(own_ran)) if own_ran else None,
                                   "experiments_completed": sum(e["status"] == "completed" for e in c["experiments"]),
                                   "mutation_score": (c["mutation"] or {}).get("mutation_score")}
            rows[algo] = row
            print(f"[{scen}] {algo}: A={ev_a['pass_rate']:.2f} B={ev_b['pass_rate']:.2f} C={ev_c['pass_rate']:.2f} (C status {c['status']})", flush=True)
            # repeatability of condition C
            if a.reps > 1:
                reps = [c] + [run_c(algo) for _ in range(a.reps - 1)]
                sig = lambda r: (sha_sources(r["sources"]), tuple(sorted((t["id"], t["status"]) for t in r["tests"])),
                                 tuple(sorted((e["id"], (e["metrics"] or {}).get("overall_mean")) for e in r["experiments"])),
                                 tuple(sorted((x["id"], x["verdict"]) for x in r["claims"])))
                out["repeatability"][f"{scen}/{algo}"] = {"runs": len(reps), "identical": all(sig(r) == sig(reps[0]) for r in reps),
                                                           "statuses": [r["status"] for r in reps],
                                                           "wall_seconds": [round(r["wall_seconds"], 1) for r in reps]}
            row["_c_run"] = c
        out["scenarios"][scen] = {k: {kk: vv for kk, vv in v.items() if kk != "_c_run"} for k, v in rows.items()}

        if not a.skip_bugs and scen == scenarios[0]:
            for algo in papers:
                c = rows[algo]["_c_run"]
                bugs = ground_truth_bugs(sb, algo)
                detail = []
                for b in bugs:
                    det_c, nfail, flagged = c_detects(sb, algo, c, b["source"])
                    det_b = baseline.b_detects(sb, algo, b["source"])
                    detail.append({"id": b["id"], "description": b["description"], "ground_truth_detectable": b["ground_truth_detectable"],
                                   "A_detected": False, "B_detected": det_b, "C_detected": det_c,
                                   "C_failed_independent_tests": nfail, "C_claims_not_supported": flagged,
                                   "reference_failed_tests": b["ref_failed"]})
                gt = [d for d in detail if d["ground_truth_detectable"]]
                rate = lambda k: (sum(d[k] for d in gt) / len(gt)) if gt else None
                clean = c_detects(sb, algo, c, vm_sources_correct(algo))
                out["bug_detection"][algo] = {"bugs_total": len(detail), "ground_truth_detectable": len(gt),
                                              "A_rate": rate("A_detected"), "B_rate": rate("B_detected"), "C_rate": rate("C_detected"),
                                              "C_false_alarm_on_correct_implementation": clean[0], "detail": detail}
                print(f"[bugs] {algo}: detectable={len(gt)}/{len(detail)} A={rate('A_detected')} B={rate('B_detected')} C={rate('C_detected')}", flush=True)

    # held-out papers
    for algo in HELDOUT_PAPERS:
        if provider == "offline_reference":
            out["heldout"][algo] = {"status": "skipped", "reason": "the offline reference provider has no knowledge of this held-out paper by design; "
                                                                     "run with GEMINI_API_KEY to evaluate (no result is reported or invented)"}
        else:
            c = run_c(algo)
            ev = evaluate_with_reference(sb, algo, c["sources"]) if c["sources"] else None
            out["heldout"][algo] = {"status": c["status"], "reference": ev, "claims": len(c["claims"]), "usage": c["usage"]}

    path = save_json(f"benchmark_{provider}.json", out)
    md = render_md(out)
    (RESULTS / f"benchmark_{provider}.md").write_text(md, encoding="utf-8")
    print("\n" + md)
    print("wrote", path)
    shutil.rmtree(STORAGE, ignore_errors=True)
    return 0


def vm_sources_correct(algo):
    from .seeded_bugs import correct_sources
    return correct_sources(algo)


INTERPRETATION = {
    "offline_reference": (
        "PROVIDER = offline reference (scripted knowledge base, NOT an LLM). These numbers validate the pipeline's mechanics "
        "(grounding, sandboxing, independent tests, diagnosis, repair loop, experiments) on three algorithms whose reference "
        "knowledge was written together with the tests. They are NOT evidence that ReproForge generates better code than "
        "a language model: in 'clean' scenarios every condition receives the same correct draft, and in 'fault' scenarios the "
        "first draft contains a known injected defect. The informative differences are (1) whether a defect is detected and "
        "repaired without a human and (2) whether bugs seeded into an implementation are detected by independently derived tests "
        "versus tests derived from the implementation itself. The held-out paper cannot be evaluated offline. "
        "Reference tests and seeded bugs were written by the system developer, not by a third party."),
    "gemini": ("PROVIDER = Gemini. Results reflect an actual LLM on identical papers, interface contract, sandbox and budgets. "
               "Reference tests and seeded bugs were written by the system developer, not by a third party; "
               "sample sizes are small (3 development papers + 1 held-out)."),
}


def render_md(o: dict) -> str:
    L = [f"# ReproForge benchmark ({o['provider']}, {o['model']}, {o['date']})", "", f"> {o['interpretation']}", ""]
    for scen, rows in o["scenarios"].items():
        L += [f"## Scenario: {scen}", "", "| paper | cond | executable | ref-test pass rate | claim verification rate | repairs | LLM calls | tokens | seconds |", "|---|---|---|---|---|---|---|---|---|"]
        for algo, r in rows.items():
            for k, v in r.items():
                cvr = "n/a" if v.get("claim_verification_rate") is None else f"{v['claim_verification_rate']:.0%}"
                L.append(f"| {algo} | {k} | {v['executable']} | {v['passed']}/{v['total']} ({v['pass_rate']:.0%}) | {cvr} | {v.get('repairs', 0)} | {v.get('llm_calls')} | {v.get('tokens')} | {v.get('seconds')} |")
        L.append("")
    if o["bug_detection"]:
        L += ["## Detection of deliberately introduced implementation errors", "",
              "Bugs counted only if the reference tests detect them (ground-truth detectable). A has no verification step.", "",
              "| paper | seeded bugs | ground-truth detectable | A | B (self-tests) | C (independent tests) | C false alarm on correct code |", "|---|---|---|---|---|---|---|"]
        f = lambda x: "n/a" if x is None else f"{x:.0%}"
        for algo, b in o["bug_detection"].items():
            L.append(f"| {algo} | {b['bugs_total']} | {b['ground_truth_detectable']} | {f(b['A_rate'])} | {f(b['B_rate'])} | {f(b['C_rate'])} | {b['C_false_alarm_on_correct_implementation']} |")
        L.append("")
    if o["repeatability"]:
        L += ["## Reproducibility across repeated runs of C", "", "| run | repeats | identical sources/tests/experiments/verdicts | statuses |", "|---|---|---|---|"]
        for k, v in o["repeatability"].items():
            L.append(f"| {k} | {v['runs']} | {v['identical']} | {v['statuses']} |")
        L.append("")
    L += ["## Held-out paper", ""]
    for k, v in o["heldout"].items():
        L.append(f"- **{k}**: {v['status']}" + (f" - {v['reason']}" if v.get("reason") else ""))
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
