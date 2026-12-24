"""Genuine Gemini validation, one step per invocation (quota-safe, resumable, append-only evidence).

    py -3.13 -I -S -B verification\\gemini_live.py model
    py -3.13 -I -S -B verification\\gemini_live.py run adam|layernorm_heldout|focal_loss|attention
    py -3.13 -I -S -B verification\\gemini_live.py cache attention
    py -3.13 -I -S -B verification\\gemini_live.py review
    py -3.13 -I -S -B verification\\gemini_live.py repair adam
    py -3.13 -I -S -B verification\\gemini_live.py bench adam
    py -3.13 -I -S -B verification\\gemini_live.py ablation adam
    py -3.13 -I -S -B verification\\gemini_live.py summary

* Provider is ALWAYS Gemini here; the scripted offline provider is never used (asserted). No fallback.
* Key and model are read from ../backend/.env into this process only. The key is never printed or written.
* Storage, cache and evidence live in verification/gemini-evidence/ (separate from offline results and the dev DB).
* Exit code 3 = quota/rate limit reached: stop issuing requests.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import site
import sys
import time
import traceback
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
EVID = ROOT / "verification" / "gemini-evidence"
EVID.mkdir(parents=True, exist_ok=True)
LOG = EVID / "live.jsonl"
key = hashlib.sha256((BACKEND / "requirements.windows.lock.txt").read_bytes()).hexdigest()[:16]
site.addsitedir(str(Path(os.environ["LOCALAPPDATA"]) / "ReproForge" / "native-packages" / key))
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
from dotenv import dotenv_values  # noqa: E402

_env = dotenv_values(ROOT.parent / "backend" / ".env", interpolate=False)
os.environ.update(STORAGE_DIR=str(EVID / "storage"), DATABASE_URL="", LLM_PROVIDER="gemini", OFFLINE_FAULT_INJECTION="false",
                  GEMINI_API_KEY=_env.get("GEMINI_API_KEY") or "", GEMINI_MODEL=_env.get("GEMINI_MODEL") or "gemini-3.5-flash-lite")
del _env

from app.config import get_settings  # noqa: E402
from app.database.repositories import ProjectRepo, RecordRepo, RunRepo  # noqa: E402
from app.database.session import init_db, session_scope  # noqa: E402
from app.services.llm_client import GeminiClient, LLMError, QuotaExhausted, make_llm  # noqa: E402

S = get_settings()
assert S.resolved_provider == "gemini" and S.gemini_api_key, "Gemini key/provider not configured; no request sent"
PAPERS = BACKEND / "benchmarks" / "papers"
REFS = BACKEND / "benchmarks" / "reference_tests"
BUDGET = {"max_runtime_seconds": 900, "max_repair_iterations": 2, "max_experiments": 2, "max_tokens": 40000, "objective": None}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record(step, **data):
    data = {"step": step, "time": now(), "model": S.gemini_model, **data}
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(data, default=str) + "\n")
    print(json.dumps({k: data[k] for k in list(data)[:12]}, default=str)[:1500], flush=True)
    return data


def client(budget=60000, cache=True):
    S.llm_cache = cache
    llm = make_llm(S, token_budget=budget)
    assert isinstance(llm, GeminiClient), "live Gemini required"
    return llm


def llm_totals(calls):
    real = [c for c in calls if not c.get("cache_hit")]
    by_agent = {}
    for c in real:
        a = by_agent.setdefault(c.get("agent") or "unknown", {"attempts": 0, "prompt_tokens": 0, "output_tokens": 0})
        a["attempts"] += 1
        a["prompt_tokens"] += c.get("prompt_tokens") or 0
        a["output_tokens"] += c.get("output_tokens") or 0
    return {"attempts": len(real), "failed_attempts": sum(not c.get("ok") for c in real),
            "cache_hits": sum(bool(c.get("cache_hit")) for c in calls),
            "prompt_tokens": sum(c.get("prompt_tokens") or 0 for c in real),
            "output_tokens": sum(c.get("output_tokens") or 0 for c in real),
            "latency_s": round(sum(c.get("latency_s") or 0 for c in real), 1), "by_agent": by_agent,
            "errors": [c.get("error") for c in real if c.get("error")][:6]}


# ----------------------------------------------------------------------------------------------------------------- steps
def step_model():
    llm = client()
    info = llm._client.models.get(model=S.gemini_model)
    acts = list(info.supported_actions or [])
    toks = llm._client.models.count_tokens(model=S.gemini_model, contents="ReproForge connectivity check").total_tokens
    return record("model", name=info.name, supported_actions=acts, generate=("generateContent" in acts),
                  count_tokens_probe=toks, billing="free-tier status cannot be read through the API; no billing setting was "
                                                   "changed; requests stop at the first 429/RESOURCE_EXHAUSTED")


def _reference(algo, sources):
    if not (REFS / algo / "test_reference.py").exists() or not sources:
        return None
    from benchmarks.common import evaluate_with_reference
    from app.services.sandbox import DockerSandbox
    return evaluate_with_reference(DockerSandbox(S), algo, sources)


def _evidence(rid, algo):
    from app.agents.verification import VerificationAgent
    from app.services import version_manager as vm
    from app.services.artifact_manager import package_path
    from app.services.experiment_runner import comparison_outcome
    with session_scope() as db:
        run = RunRepo(db).get(rid)
        rr = RecordRepo(db)
        g = lambda k: rr.list(rid, k)  # noqa: E731
        ev = dict(status=run.status, error=run.error, provider=run.provider, usage=dict(run.usage or {}), claims=g("claim"),
                  tests=g("test"), experiments=g("experiment"), assumptions=g("assumption"), diagnoses=g("diagnosis"),
                  repairs=g("repair"), amendments=g("test_amendment"), reviews=g("test_review"), calls=g("llm_call"),
                  extraction=rr.get(rid, "extraction", "extraction") or {}, mutation=rr.get(rid, "mutation", "mutation"))
    assert ev["provider"] == "gemini", ev["provider"]
    versions = vm.all_versions(rid)
    latest = vm.latest_files(rid)
    src = {p: v.content for p, v in latest.items() if v.role == "source"}
    # --- invariants: verdicts are a deterministic function of executed evidence
    invalid = VerificationAgent.invalidated_tests(ev["reviews"], ev["amendments"], ev["tests"])
    recomputed = {b: {c["id"]: c["verdict"] for c in VerificationAgent.compute_verdicts([dict(c) for c in ev["claims"]],
                                                                                      ev["tests"], ev["experiments"], b, invalid)}
                  for b in (False, True)}
    stored = {c["id"]: c["verdict"] for c in ev["claims"]}
    outcomes = {e["id"]: comparison_outcome(e)["status"] for e in ev["experiments"]}
    problems = []
    if stored and stored not in (recomputed[False], recomputed[True]):
        problems.append("stored verdicts differ from recomputation over the stored evidence")
    for c in ev["claims"]:
        lt = [t for t in ev["tests"] if c["id"] in t["claim_ids"]]
        le = [e for e in ev["experiments"] if c["id"] in ((e.get("configuration") or {}).get("claim_ids") or [])]
        lt = [t for t in lt if t["name"] not in invalid]
        if c["verdict"] == "supported" and not (any(t["status"] == "passed" for t in lt)
                                                or any(outcomes[e["id"]] == "consistent" for e in le)):
            problems.append(f"{c['id']} supported without a passed test or consistent comparison")
        if c["verdict"] == "contradicted_under_tested_conditions" and not (
                any(t["status"] == "failed" for t in lt) or any(outcomes[e["id"]] == "inconsistent" for e in le)):
            problems.append(f"{c['id']} contradicted without a failed assertion or inconsistent comparison")
    tests_v1 = [v["created_at"] for v in versions if v["role"] == "test" and v["version"] == 1]
    src_v1 = [v["created_at"] for v in versions if v["role"] == "source" and v["version"] == 1]
    if tests_v1 and src_v1 and max(tests_v1) > min(src_v1):
        problems.append("a test file v1 was created after source generation began")
    authors = sorted({v["author"] for v in versions if v["role"] == "test"})
    if not set(authors) <= {"verification", "system"}:
        problems.append(f"test files written by {authors}")
    pkg = package_path(rid)
    zip_ok = None
    if pkg.exists():
        z = zipfile.ZipFile(io.BytesIO(pkg.read_bytes()))
        zip_ok = z.testzip() is None and "report/report.json" in z.namelist()
    ext = ev["extraction"]
    return {
        "run_id": rid, "status": ev["status"], "error": ev["error"], "provider": ev["provider"],
        "usage_tokens": ev["usage"].get("tokens"), "elapsed_seconds": ev["usage"].get("elapsed_seconds"),
        "repair_iterations": ev["usage"].get("repair_iterations"), "llm": llm_totals(ev["calls"]),
        "llm_tasks": [(c.get("task"), c.get("ok"), c.get("cache_hit", False), (c.get("prompt_tokens") or 0) + (c.get("output_tokens") or 0))
                      for c in ev["calls"]],
        "understanding": {"algorithm_id": ext.get("algorithm_id"), "claims": len(ext.get("claims", [])),
                          "equations": len(ext.get("equations", [])), "components": [c.get("file") for c in ext.get("components", [])],
                          "missing_details": [d.get("parameter") for d in ext.get("missing_details", [])],
                          "warnings": ext.get("warnings", [])[:6]},
        "tests": {s: sum(t["status"] == s for t in ev["tests"]) for s in ("passed", "failed", "error", "skipped")},
        "failing_tests": [(t["name"], (t.get("actual") or "")[:140]) for t in ev["tests"] if t["status"] in ("failed", "error")],
        "claims": [{"id": c["id"], "verdict": c["verdict"], "page": c["source_page"], "statement": c["statement"][:140],
                    "evidence": c.get("evidence_summary")} for c in ev["claims"]],
        "experiments": [{"id": e["id"], "status": e["status"], "comparison": outcomes[e["id"]],
                         "conclusion": (e.get("conclusion") or "")[:220]} for e in ev["experiments"]],
        "assumptions": [{"id": a["id"], "status": a["status"], "risk": a["risk_level"]} for a in ev["assumptions"]],
        "diagnoses": [(d["category"], d["summary"][:160]) for d in ev["diagnoses"]],
        "repairs": [(r.get("iteration"), r.get("diagnosis"), (r.get("root_cause") or "")[:200]) for r in ev["repairs"]],
        "test_amendments": [(a["path"], a["justification"][:200]) for a in ev["amendments"]],
        "test_reviews": [(r["tests"], r["test_valid"], r["reason"][:200]) for r in ev["reviews"]],
        "tests_invalidated_by_review": sorted(invalid),
        "mutation_score": (ev["mutation"] or {}).get("mutation_score"),
        "files": {p: v.version for p, v in latest.items()}, "test_authors": authors,
        "reference": _reference(algo, src), "zip_ok": zip_ok, "invariant_problems": problems,
        "sources": src,
    }


def _new_run(algo, budget):
    from app.utils.storage import paper_path
    pdf = (PAPERS / f"{algo}.pdf").read_bytes()
    with session_scope() as db:
        p = ProjectRepo(db).create(f"gemini-{algo}", None)
        ProjectRepo(db).touch(p, paper_filename=f"{algo}.pdf", status="paper_uploaded")
        run = RunRepo(db).create(p.id, {**BUDGET, **budget})
        ProjectRepo(db).touch(p, latest_run_id=run.id)
        pid, rid = p.id, run.id
    paper_path(pid).write_bytes(pdf)
    return rid


def _execute(rid):
    """Run to a terminal state. One bounded resume after a per-minute rate limit; stop on anything else."""
    from app.orchestration.graph import RunExecutor
    t0 = time.time()
    status = RunExecutor(rid).execute()
    resumed = False
    with session_scope() as db:
        err = (RunRepo(db).get(rid).error or {})
    if status == "failed" and err.get("code") == "LLM_QUOTA_EXHAUSTED":
        record("rate_limit", run_id=rid, message=err.get("message"), action="waiting 65 s, then ONE checkpoint resume")
        time.sleep(65)
        with session_scope() as db:
            r = RunRepo(db).get(rid)
            RunRepo(db).update(r, status="queued", cancel_requested=0, error=None, finished_at=None)
        status = RunExecutor(rid).execute(resume=True)
        resumed = True
    return status, round(time.time() - t0, 1), resumed


def step_run(algo, budget=None, label=None, cache=True):
    S.llm_cache = cache
    rid = _new_run(algo, budget or {})
    status, wall, resumed = _execute(rid)
    ev = _evidence(rid, algo)
    out = record(label or f"run:{algo}", paper=algo, wall_seconds=wall, resumed_after_rate_limit=resumed, cache=cache,
                 budget={**BUDGET, **(budget or {})}, **ev)
    if (ev["error"] or {}).get("code") == "LLM_QUOTA_EXHAUSTED":
        raise QuotaExhausted("quota exhausted during run")
    return out


def step_cache(algo):
    from app.agents.understanding import UnderstandingAgent
    from app.services.pdf_parser import parse_pdf
    raw = (PAPERS / f"{algo}.pdf").read_bytes()
    llm = client(budget=0, cache=True)  # budget 0: ANY real request would raise BudgetExceeded
    u = UnderstandingAgent(llm).run(parse_pdf(raw), raw)
    last = llm.call_log[-1]
    return record("cache", paper=algo, cache_hit=bool(last.get("cache_hit")), new_tokens=llm.usage.total,
                  saved_tokens=(last.get("saved_prompt_tokens") or 0) + (last.get("saved_output_tokens") or 0),
                  claims=len(u.claims), process_pid=os.getpid())


def step_review():
    spec = importlib.util.spec_from_file_location("verify_gemini", BACKEND / "scripts" / "verify_gemini.py")
    vg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vg)
    from app.services.sandbox import DockerSandbox
    llm = client(budget=20000, cache=False)
    try:
        res = vg.review_probe(llm, DockerSandbox(S))
        ok = True
    except RuntimeError as e:
        res, ok = {"error": str(e)}, False
    return record("review_invalid_test", ok=ok, llm=llm_totals(llm.call_log), **res,
                  protocol="assert square(3)==6 against correct square; reviewer must amend; amended test must PASS on x*x "
                           "and FAIL on x+x, both executed in Docker")


def _load_runner():
    spec = importlib.util.spec_from_file_location("sandbox_runner", BACKEND / "sandbox" / "runner.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def step_repair(algo):
    """Controlled diagnosis+repair: mutate Gemini's own passing code with a mutant its frozen tests detect, then let the
    implementation agent repair it from real sandbox evidence only (it never sees the tests)."""
    import ast
    from app.agents.implementation import ImplementationAgent
    from app.schemas.test_result import TestSpec
    from app.services.failure_diagnosis import diagnose_test_failures
    from app.services.sandbox import DockerSandbox
    from app.services.test_runner import parse_junit
    runs = [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines()]
    base = next((r for r in reversed(runs) if r["step"] == f"run:{algo}" and r["status"] == "completed"
                 and r["tests"]["failed"] == r["tests"]["error"] == 0), None)
    if not base:
        return record("repair_probe", paper=algo, ok=False, error="no completed, fully passing Gemini run to start from")
    rid = base["run_id"]
    with session_scope() as db:
        rr = RecordRepo(db)
        specs = [TestSpec(**s) for s in rr.list(rid, "test_spec")]
        ext = rr.get(rid, "extraction", "extraction")
        claims = rr.list(rid, "claim")
    from app.services import version_manager as vm
    latest = vm.latest_files(rid)
    tests = {p: v.content for p, v in latest.items() if v.role == "test"}
    src = {p: v.content for p, v in latest.items() if v.role == "source"}
    sb, runner = DockerSandbox(S), _load_runner()

    def run_tests(sources):
        r = sb.execute({**{p: c.encode() for p, c in sources.items()}, **{p: c.encode() for p, c in tests.items()}},
                       "pytest", {"paths": ["tests"]}, timeout=90)
        res, coll = parse_junit(r.files["junit.xml"], specs) if "junit.xml" in r.files else ([], True)
        return r, res, coll

    target = next(p for p in src if p.endswith(".py") and not p.endswith("__init__.py"))
    tree = ast.parse(src[target])
    n = runner._count_mutants(tree)
    chosen = None
    for idx in range(n):  # deterministic: first mutant the frozen tests kill
        m = runner._Mutator(idx)
        mutated = ast.unparse(ast.fix_missing_locations(m.visit(ast.parse(src[target]))))
        r, res, coll = run_tests({**src, target: mutated})
        if any(t.status == "failed" for t in res) and not coll:
            chosen = (idx, m.info, mutated, r, res)
            break
    if not chosen:
        return record("repair_probe", paper=algo, ok=False, error=f"no mutant among {n} was detected by the frozen tests")
    idx, info, mutated, r, res = chosen
    d = diagnose_test_failures(res, r, False, 1)
    failures = [t.model_dump() for t in res if t.status in ("failed", "error")]
    llm = client(budget=20000, cache=False)
    decision = ImplementationAgent(llm).repair({**ext, "claims": claims}, {**src, target: mutated}, failures, d.to_dict(), 1)
    repaired = {**src, target: mutated, **{f.path: f.content for f in decision.files if f.path in src}}
    r2, res2, coll2 = run_tests(repaired)
    ok = (not coll2 and res2 and all(t.status in ("passed", "skipped") for t in res2) and any(t.status == "passed" for t in res2))
    return record("repair_probe", paper=algo, ok=bool(ok), base_run=rid, file=target, mutant=info, mutant_index=idx,
                  diagnosis=d.category, failing_before=[t.name for t in res if t.status == "failed"],
                  after={s: sum(t.status == s for t in res2) for s in ("passed", "failed", "error", "skipped")},
                  root_cause=decision.root_cause[:300], test_suspect=decision.test_suspect, llm=llm_totals(llm.call_log),
                  agent_saw_tests=False)


def _contract(algo):
    from app.agents.reference_kb import SPECS
    return ("Interface contract (use EXACTLY these module paths, names and signatures):\n- " + "\n- ".join(SPECS[algo]["requirements"]))


def step_bench(algo):
    """A vs B vs C on one paper: same model, same interface contract text, cache off, independent reference tests."""
    from benchmarks import baseline
    from app.services.sandbox import DockerSandbox
    pdf = (PAPERS / f"{algo}.pdf").read_bytes()
    sb = DockerSandbox(S)
    rows = {}
    for cond in ("A", "B"):
        llm = client(budget=40000, cache=False)
        t0 = time.time()
        try:
            if cond == "A":
                src, meta = baseline.condition_a(llm, pdf, algo)
            else:
                src, meta = baseline.condition_b(llm, sb, pdf, algo, max_repairs=2)
            err = None
        except QuotaExhausted:
            raise
        except Exception as e:
            src, meta, err = {}, {}, f"{type(e).__name__}: {str(e)[:200]}"
        rows[cond] = {"seconds": round(time.time() - t0, 1), "llm": llm_totals(llm.call_log), "reference": _reference(algo, src),
                      "error": err, "repairs": meta.get("repairs"), "self_tests_pass": meta.get("self_tests_pass"),
                      "claims": None, "claims_with_executed_evidence": None}
        record(f"bench:{algo}:{cond}", **rows[cond])
    c = step_run(algo, budget={"max_experiments": 1, "objective": _contract(algo)}, label=f"bench:{algo}:C", cache=False)
    covered = sum(cl["verdict"] in ("supported", "partially_supported", "contradicted_under_tested_conditions") for cl in c["claims"])
    rows["C"] = {"seconds": c["wall_seconds"], "llm": c["llm"], "reference": c["reference"], "error": c["error"],
                 "repairs": c["repair_iterations"], "claims": len(c["claims"]), "claims_with_executed_evidence": covered,
                 "status": c["status"], "run_id": c["run_id"]}
    return record(f"bench:{algo}:summary", paper=algo, rows=rows)


def step_ablation(algo):
    out = {}
    for name, b in (("no_repair", {"max_repair_iterations": 0}), ("no_experiments", {"max_experiments": 0})):
        r = step_run(algo, budget={**b, "objective": _contract(algo)}, label=f"ablation:{algo}:{name}", cache=False)
        out[name] = {"status": r["status"], "reference": r["reference"], "tests": r["tests"], "llm": r["llm"],
                     "claims": {v: sum(c["verdict"] == v for c in r["claims"]) for v in {c["verdict"] for c in r["claims"]}}}
    return record(f"ablation:{algo}:summary", paper=algo, variants=out)


def step_summary():
    rows = [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines()]
    for r in rows:
        r.pop("sources", None)
    real = sum((r.get("llm") or {}).get("prompt_tokens", 0) + (r.get("llm") or {}).get("output_tokens", 0)
               for r in rows if r["step"].startswith(("run:", "bench:", "ablation:", "review", "repair")) and "summary" not in r["step"])
    out = BACKEND / "benchmarks" / "results" / "gemini-live-20261224.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"provider": "gemini", "model": S.gemini_model, "steps": rows, "total_tokens_all_steps": real},
                              indent=2, default=str), encoding="utf-8")
    print("total real tokens across recorded steps:", real, "| wrote", out)


if __name__ == "__main__":
    cmd, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
    init_db()
    fn = {"model": step_model, "run": lambda: step_run(arg), "cache": lambda: step_cache(arg), "review": step_review,
          "repair": lambda: step_repair(arg), "bench": lambda: step_bench(arg), "ablation": lambda: step_ablation(arg),
          "runfresh": lambda: step_run(arg, label=f"run:{arg}", cache=False),
          "benchc": lambda: step_run(arg, budget={"max_experiments": 1, "objective": _contract(arg)}, label=f"bench:{arg}:C", cache=False),
          "summary": step_summary}[cmd]
    try:
        fn()
    except QuotaExhausted as e:
        record("quota_exhausted", command=cmd, arg=arg, message=str(e)[:200])
        sys.exit(3)
    except LLMError as e:
        record("llm_error", command=cmd, arg=arg, message=str(e)[:300])
        sys.exit(4)
    except Exception as e:
        record("harness_error", command=cmd, arg=arg, error=f"{type(e).__name__}: {str(e)[:300]}", trace=traceback.format_exc()[-1200:])
        sys.exit(1)
