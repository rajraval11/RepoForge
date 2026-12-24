"""Bounded live verification. Only use with an independently confirmed free-tier project."""
import json
import os

from app.agents.understanding import UnderstandingAgent
from app.agents.verification import VerificationAgent
from app.services.llm_client import GeminiClient, make_llm
from app.services.pdf_parser import parse_pdf
from app.services.sandbox import DockerSandbox
from app.services.test_runner import parse_junit

BAD_TEST = """from reproduction.example import square

def test_square():
    assert square(3) == 6
"""
TEST_PATH = "tests/test_square.py"


def review_probe(client, sandbox):
    def check(test, implementation):
        files = {TEST_PATH: test.encode(), "reproduction/__init__.py": b"",
                 "reproduction/example.py": implementation.encode()}
        run = sandbox.execute(files, "pytest", {"paths": ["tests"]}, timeout=45)
        if run.timed_out or run.oom_killed or run.infra_error or "junit.xml" not in run.files:
            raise RuntimeError("Review sandbox incomplete")
        results, collection = parse_junit(run.files["junit.xml"], [])
        if collection or len(results) != 1 or results[0].name != "test_square":
            raise RuntimeError("Invalid review test collection")
        return results[0]

    correct = "def square(x): return x*x"
    wrong = "def square(x): return x+x"
    failure = check(BAD_TEST, correct)
    if failure.status != "failed":
        raise RuntimeError("Deliberately invalid assertion did not fail")
    valid, reason, amended = VerificationAgent(client).review_failing_test(
        {TEST_PATH: BAD_TEST}, [{**failure.model_dump(), "claim_ids": ["square"]}],
        [{"id": "square", "statement": "For integer x, square(x) returns x multiplied by itself."}],
        "", ["test_square"])
    if valid or not amended or not reason.strip():
        raise RuntimeError("Reviewer did not fix the invalid test")
    test = amended[TEST_PATH]
    if check(test, correct).status != "passed" or check(test, wrong).status != "failed":
        raise RuntimeError("Amendment failed the positive or negative control")
    return {"accepted": True, "reason": reason, "corrected_test": test}


def main():
    if os.getenv("LLM_PROVIDER") != "gemini" or os.getenv("RF_FREE_TIER_CONFIRMED") != "1":
        raise SystemExit("Use only with a verified free-tier project. No requests sent.")
    from benchmarks.evaluate import STORAGE, HERE, run_c, baseline, evaluate_with_reference
    from app.config import get_settings
    from app.database.session import init_db
    from app.orchestration.graph import run_manager

    # evaluate creates fresh storage before the first settings lookup.
    s = get_settings()
    if s.storage_dir != STORAGE or s.database_url or not s.gemini_api_key:
        raise SystemExit("Isolated storage or Gemini configuration missing")
    sandbox = DockerSandbox(s)
    if not run_manager.available() or not sandbox.check()["available"]:
        raise SystemExit("SQLite and Docker are required. No requests sent.")
    init_db()
    s.llm_cache = True
    s.llm_explanations = s.offline_fault_injection = False
    log = STORAGE / "live.jsonl"
    print("Private evidence directory", STORAGE, flush=True)

    def record(stage, **values):
        with log.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"stage": stage, "model": s.gemini_model, **values}) + "\n")
        print(stage, values.get("status", ""), "tokens", values.get("tokens", 0), flush=True)

    def client():
        llm = make_llm(s, token_budget=30000)
        if not isinstance(llm, GeminiClient):
            raise RuntimeError("Live Gemini required")
        return llm

    info = client()._client.models.get(model=s.gemini_model)
    if "generateContent" not in (info.supported_actions or []):
        raise RuntimeError("Model does not advertise generation")
    record("model", name=info.name)
    budget = {"max_tokens": 30000, "max_repair_iterations": 2, "max_experiments": 1}

    def reproduce(name, label):
        c = run_c(name, budget)
        if c["provider"] != "gemini":
            raise RuntimeError("Unexpected provider")
        counts = {k: sum(t["status"] == k for t in c["tests"]) for k in ("passed", "failed", "error", "skipped")}
        record(label, run=c["run_id"], status=c["status"], counts=counts, tokens=c["usage"].get("tokens"),
               usage=c["usage"], verdicts={v["id"]: v["verdict"] for v in c["claims"]})
        if not counts["failed"] and not counts["passed"] and any(
                v["verdict"] == "contradicted_under_tested_conditions" for v in c["claims"]):
            raise RuntimeError("Inspect contradictions without executed assertions")
        return c

    reproduce("focal_loss", "focal_loss")
    reproduce("attention", "attention")
    raw = (HERE / "papers/attention.pdf").read_bytes()
    cached = client()
    cached.token_budget = 0
    UnderstandingAgent(cached).run(parse_pdf(raw), raw)
    if not cached.call_log[-1]["cache_hit"] or cached.usage.total:
        raise RuntimeError("Persistent cache check failed")
    record("cache", hit=True)
    s.llm_cache = False
    reviewer = client()
    result = review_probe(reviewer, sandbox)
    record("invalid_test_review", tokens=reviewer.usage.total, **result)
    pdf = (HERE / "papers/adam.pdf").read_bytes()
    for label in ("A", "B", "C"):
        if label == "C":
            c = reproduce("adam", "C_pipeline")
            sources, tokens = c["sources"], c["usage"].get("tokens")
        else:
            llm = client()
            if label == "A":
                sources, _ = baseline.condition_a(llm, pdf, "adam")
            else:
                sources, _ = baseline.condition_b(llm, sandbox, pdf, "adam", max_repairs=2)
            tokens = llm.usage.total
        score = evaluate_with_reference(sandbox, "adam", sources)
        if score["timed_out"] or score["total"] != 8:
            raise RuntimeError(f"Incomplete reference evidence for {label}")
        record("benchmark_" + label, paper="adam", tokens=tokens, score=score, sources=sources)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never print arbitrary provider response bodies, URLs, or credentials.
        raise SystemExit(f"Verification stopped ({type(exc).__name__}). Check private evidence before retrying.") from None
