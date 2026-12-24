"""Builds the Reproduction Report (JSON + HTML) from persisted evidence only."""
from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..database.repositories import ProjectRepo, RecordRepo, RunRepo
from ..database.session import session_scope, utcnow_iso
from ..schemas.report import Report
from . import version_manager as vm
from .assumption_registry import _usable as _usable_exp
from .experiment_runner import comparison_outcome

_env = Environment(loader=FileSystemLoader(str(Path(__file__).parent.parent / "templates")),
                   autoescape=select_autoescape(["html"]))


def _limitations(run, ext: dict, tests: list[dict], assumptions: list[dict], experiments: list[dict],
                 mutation: dict | None, env: dict, diagnoses: list[dict], amendments: list[dict] = ()) -> list[str]:
    out = ["Component-level reproduction only: this does not reproduce the complete paper (no large-scale training, original datasets or hardware).",
           "Experiments use synthetic data with fixed seeds unless a dataset was uploaded; reported values from the paper are compared only where the experiment is marked comparison_valid."]
    amended = [a for a in amendments if str(a.get("justification", "")).startswith("REVIEWED")]
    if amended:
        out.append(f"{len(amended)} frozen test file(s) were amended AFTER an implementation failure, following an independent review by the verification agent (recorded with justification). Human review of these amendments is recommended: " + "; ".join(a["path"] for a in amended))
    if (run.usage or {}).get("fault_injection"):
        out.append("TEST MODE: the first implementation draft deliberately contained a known defect (fault injection) to exercise "
                   "the diagnosis/repair loop; the repair shown is scripted, not model reasoning.")
    if run.provider == "offline_reference":
        out.append("Generated with the OFFLINE REFERENCE provider (scripted knowledge base, not an LLM). Code, tests and repairs "
                   "are therefore not evidence of LLM capability; use Gemini for general papers.")
    if ext.get("warnings"):
        out.extend(f"Extraction warning: {w}" for w in ext["warnings"][:8])
    skipped = [t["name"] for t in tests if t["status"] == "skipped"]
    if skipped:
        out.append(f"{len(skipped)} test(s) were skipped. See the recorded reasons for {', '.join(skipped)}.")
    uninv = [a["id"] for a in assumptions if a["status"] != "investigated"]
    if uninv:
        out.append(f"Assumptions not investigated experimentally: {', '.join(uninv)}.")
    if mutation is None:
        out.append("Mutation testing was not performed; the strength of the test suite is unmeasured.")
    elif mutation.get("mutants"):
        out.append(f"Mutation analysis sampled {len(mutation['mutants'])} of {mutation.get('total_candidates')} possible mutants "
                   f"(score {mutation.get('mutation_score'):.0%}); it is a sample, and survivors may be equivalent mutants.")
    if any(e["status"] == "failed" for e in experiments):
        out.append("At least one experiment failed to execute; its results are absent, not zero.")
    empty = [e["id"] for e in experiments if e["status"] == "completed" and not _usable_exp(e)]
    if empty:
        out.append(f"Experiment(s) {', '.join(empty)} completed without usable finite measurements; they are not evidence for any claim.")
    for e in experiments:
        o = comparison_outcome(e)
        if o["status"] == "unusable":
            out.append(f"Declared comparison in {e['id']} could not be evaluated: {o['reason']}.")
    for d in diagnoses:
        if d["category"] in ("resource_limitation", "dependency_or_environment_failure", "unexplained_scientific_discrepancy"):
            out.append(f"Unresolved diagnosis ({d['category']}): {d['summary']}")
    if run.status in ("partial", "failed", "cancelled"):
        out.append(f"The run ended with status '{run.status}'; results are incomplete" + (f" ({run.error['message']})" if run.error else "") + ".")
    return out


def build_report(run_id: str, *, final_state: tuple[str, dict | None] | None = None) -> Report:
    with session_scope() as db:
        run = RunRepo(db).get(run_id)
        if final_state:
            db.expunge(run)  # render the final state before publishing it to polling clients
            run.status, run.error = final_state
        project = ProjectRepo(db).get(run.project_id)
        rr = RecordRepo(db)
        ext = rr.get(run_id, "extraction", "extraction") or {}
        claims, tests = rr.list(run_id, "claim"), rr.list(run_id, "test")
        experiments, assumptions = rr.list(run_id, "experiment"), rr.list(run_id, "assumption")
        mutation = rr.get(run_id, "mutation", "mutation")
        diagnoses = rr.list(run_id, "diagnosis")
        env = rr.get(run_id, "environment", "environment") or {}
        amendments = rr.list(run_id, "test_amendment")
        test_runs, repairs = rr.list(run_id, "test_run"), rr.list(run_id, "repair")
        llm_calls = rr.list(run_id, "llm_call")
        counts: dict[str, int] = {}
        for c in claims:
            counts[c["verdict"]] = counts.get(c["verdict"], 0) + 1
        ran = [t for t in tests if t["status"] in ("passed", "failed")]
        summary = {
            "claims_total": len(claims), "verdict_counts": counts,
            "tests_total": len(tests), "tests_passed": sum(t["status"] == "passed" for t in tests),
            "tests_failed": sum(t["status"] == "failed" for t in tests),
            "tests_error": sum(t["status"] == "error" for t in tests),
            "tests_skipped": sum(t["status"] == "skipped" for t in tests),
            "independent_test_pass_rate": (sum(t["status"] == "passed" for t in ran) / len(ran)) if ran else None,
            "experiments_total": len(experiments), "experiments_completed": sum(e["status"] == "completed" for e in experiments),
            "experiments_with_usable_measurements": sum(e["status"] == "completed" and _usable_exp(e) for e in experiments),
            "comparisons": {k: sum(comparison_outcome(e)["status"] == k for e in experiments)
                            for k in ("consistent", "inconsistent", "unusable")},
            "mutation_score": (mutation or {}).get("mutation_score"),
            "repair_iterations_used": (run.usage or {}).get("repair_iterations", 0),
            "tokens_used": (run.usage or {}).get("tokens", 0), "elapsed_seconds": (run.usage or {}).get("elapsed_seconds"),
            "llm": {"calls": len(llm_calls), "failed_attempts": sum(not c.get("ok") for c in llm_calls),
                    "prompt_tokens": sum(c.get("prompt_tokens") or 0 for c in llm_calls),
                    "output_tokens": sum(c.get("output_tokens") or 0 for c in llm_calls),
                    "total_latency_seconds": round(sum(c.get("latency_s") or 0 for c in llm_calls), 2),
                    "by_task": {t: sum(1 for c in llm_calls if c.get("task") == t) for t in sorted({c.get("task") for c in llm_calls})},
                    "by_agent": {a: {"calls": sum(1 for c in llm_calls if c.get("agent") == a and not c.get("cache_hit")), "prompt_tokens": sum(c.get("prompt_tokens") or 0 for c in llm_calls if c.get("agent") == a), "output_tokens": sum(c.get("output_tokens") or 0 for c in llm_calls if c.get("agent") == a)} for a in sorted({c.get("agent") for c in llm_calls if c.get("agent")})},
                    "cache_hits": sum(bool(c.get("cache_hit")) for c in llm_calls),
                    "tokens_saved_by_cache": sum((c.get("saved_prompt_tokens") or 0) + (c.get("saved_output_tokens") or 0) for c in llm_calls),
                    "errors": [c["error"] for c in llm_calls if c.get("error")][:10]},
        }
        report = Report(
            run_id=run_id, project_id=project.id, generated_at=utcnow_iso(), run_status=run.status,
            scope="component_level", title=ext.get("title"),
            provider={"name": run.provider, "model": (run.usage or {}).get("model")},
            summary=summary, claims=claims, tests=tests, experiments=experiments, assumptions=assumptions,
            mutation=mutation, diagnoses=diagnoses, test_runs=test_runs, repairs=repairs, test_amendments=amendments, environment=env,
            seeds={"hypothesis": "derandomize=True (fixed)", "python_hashseed": 0,
                   "experiments": {e["id"]: (e.get("configuration") or {}).get("seeds") for e in experiments}},
            limitations=_limitations(run, ext, tests, assumptions, experiments, mutation, env, diagnoses, amendments),
            reproduction_instructions=[
                "Install Docker and build the sandbox image: docker build -t reproforge-sandbox:latest backend/sandbox",
                "Treat the package as untrusted. Never run generated Python on the host or mount a host directory.",
                "From backend, run python -m scripts.replay_package PATH_TO_ZIP to rerun tests through DockerSandbox.",
                "Compare the returned test counts with results/tests.json. Review experiment settings and seeds in results/experiments.json.",
            ])
    return report


def render_html(report: Report) -> str:
    return _env.get_template("reproduction_report.html").render(r=report.model_dump(mode="json"))
