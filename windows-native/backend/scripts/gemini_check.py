"""Verify real Gemini connectivity and structured-output compatibility for all seven LLM-facing schemas.

    python scripts/gemini_check.py [paper]        (default: adam)

Requires GEMINI_API_KEY (backend/.env). Uses the real agents and prompts; the offline provider is never used.
Writes benchmarks/results/gemini_compat.json (no secrets). Exit code 0 only if every schema round-trips.
"""
import json
import sys
import time
from pathlib import Path

from app.agents.experimentation import ExperimentationAgent
from app.agents.implementation import ImplementationAgent
from app.agents.understanding import UnderstandingAgent
from app.agents.verification import VerificationAgent
from app.config import get_settings
from app.schemas.assumption import Assumption
from app.services import assumption_registry as areg
from app.services.llm_client import GeminiClient, LLMError, make_llm
from app.services.pdf_parser import parse_pdf

s = get_settings()
if s.resolved_provider != "gemini" or not s.gemini_api_key:
    print("GEMINI_API_KEY / LLM_PROVIDER=gemini is not configured; refusing to run (no offline fallback).")
    sys.exit(3)
llm = make_llm(s)
assert isinstance(llm, GeminiClient)
paper_name = sys.argv[1] if len(sys.argv) > 1 else "adam"
pdf = (Path("benchmarks/papers") / f"{paper_name}.pdf").read_bytes()
paper = parse_pdf(pdf)
results = []


def step(name, schema_name, fn):
    t0 = time.time()
    n0 = len(llm.call_log)
    try:
        out = fn()
        ok, err = True, None
    except Exception as e:
        out, ok, err = None, False, f"{type(e).__name__}: {llm.scrub(str(e))}"
    calls = llm.call_log[n0:]
    results.append({"step": name, "schema": schema_name, "ok": ok, "error": err, "seconds": round(time.time() - t0, 2),
                    "attempts": len(calls), "prompt_tokens": sum(c["prompt_tokens"] for c in calls),
                    "output_tokens": sum(c["output_tokens"] for c in calls), "attempt_errors": [c["error"] for c in calls if c["error"]]})
    print(f"{'OK  ' if ok else 'FAIL'} {name:22s} {schema_name:20s} {results[-1]['seconds']}s "
          f"in={results[-1]['prompt_tokens']} out={results[-1]['output_tokens']} {err or ''}", flush=True)
    return out


# connectivity (plain call, no schema)
t0 = time.time()
try:
    r = llm._client.models.generate_content(model=llm.model, contents="Reply with the single word OK.")
    print(f"connectivity OK model={llm.model} {time.time() - t0:.2f}s reply={r.text.strip()[:20]!r}")
    conn = {"ok": True, "model": llm.model, "seconds": round(time.time() - t0, 2)}
except Exception as e:
    conn = {"ok": False, "error": llm.scrub(f"{type(e).__name__}: {e}")}
    print("connectivity FAILED:", conn["error"])
    Path("benchmarks/results").mkdir(exist_ok=True)
    Path("benchmarks/results/gemini_compat.json").write_text(json.dumps({"connectivity": conn}, indent=2))
    sys.exit(1)

u = step("understand", "PaperUnderstanding", lambda: UnderstandingAgent(llm).run(paper, pdf))
if u:
    print(f"   extracted claims={len(u.claims)} equations={len(u.equations)} components={len(u.components)} details={len(u.missing_details)}")
    ud = u.model_dump(mode="json")
    ver, impl, exp = VerificationAgent(llm), ImplementationAgent(llm), ExperimentationAgent(llm)
    tb = step("generate_tests", "TestBundle", lambda: ver.generate_tests(ud)[0])
    plan = step("plan", "ImplementationPlan", lambda: impl.plan(ud))
    code = step("generate_code", "CodeBundle", lambda: impl.generate(ud, plan)) if plan else None
    if code:
        cur = {f.path: f.content for f in code.files}
        fake = [{"name": "t_example", "expected": "update magnitude about alpha", "actual": "AssertionError: mismatch", "error": "assert 0.03 == 0.01"}]
        step("repair_code", "RepairDecision", lambda: impl.repair(ud, cur, fake, {"category": "incorrect_implementation", "summary": "synthetic check"}, 1))
    asm = areg.register(ud["missing_details"])
    ep = step("design_experiments", "ExperimentPlanLLM", lambda: exp.design(ud, asm, False))
    claims = [{**c, "verdict": "supported", "evidence_summary": "1/1 linked tests passed", "verdict_reason": "all linked evidence agrees", "experiment_ids": []}
              for c in ud["claims"][:2]]
    step("explain_verdicts", "VerdictExplanations", lambda: ver.llm.structured(
        "explain_verdicts", __import__("app.schemas.agent_io", fromlist=["VerdictExplanations"]).VerdictExplanations,
        "Explain verdicts.", json.dumps({"claims": claims}), context={"claims": claims}))

summary = {"connectivity": conn, "model": llm.model, "paper": paper_name, "all_ok": all(r["ok"] for r in results) and len(results) == 7,
           "schemas_ok": sum(r["ok"] for r in results), "steps": results,
           "total_prompt_tokens": llm.usage.prompt_tokens, "total_output_tokens": llm.usage.output_tokens,
           "api_attempts": len(llm.call_log), "failed_attempts": sum(not c["ok"] for c in llm.call_log)}
Path("benchmarks/results").mkdir(exist_ok=True)
Path("benchmarks/results/gemini_compat.json").write_text(json.dumps(summary, indent=2))
print(f"\n{summary['schemas_ok']}/7 schemas OK; tokens in={summary['total_prompt_tokens']} out={summary['total_output_tokens']}; "
      f"api attempts={summary['api_attempts']} (failed {summary['failed_attempts']})")
sys.exit(0 if summary["all_ok"] else 1)
