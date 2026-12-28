"""Offline protocol tests. No network, generated source execution or real credentials."""
import json
import sys
from types import SimpleNamespace

import pytest

from app.agents.verification import VerificationAgent
from app.schemas.agent_io import ReviewDecision, TestBundle
from app.services import llm_cache
from app.services.llm_client import BudgetExceeded, GeminiClient, LLMClient, LLMError, QuotaExhausted
from scripts.verify_gemini import BAD_TEST, TEST_PATH


def fake_client(monkeypatch, generate):
    monkeypatch.setitem(sys.modules, "google.genai", SimpleNamespace(types=SimpleNamespace()))
    c = GeminiClient.__new__(GeminiClient)
    LLMClient.__init__(c)
    c.model = "fake-model"
    c.secret = "fake-key"
    c.use_cache = True
    c._client = SimpleNamespace(models=SimpleNamespace(generate_content=generate))
    c._config = lambda *args: None
    return c


def test_cache_hit_after_reopening_and_schema_failure_telemetry(monkeypatch):
    replies = iter(["{}", '{"test_valid":true,"reason":"fixture"}'])

    def generate(**kw):
        return SimpleNamespace(text=next(replies), usage_metadata=SimpleNamespace(
            prompt_token_count=5, candidates_token_count=3, thoughts_token_count=2))

    first = fake_client(monkeypatch, generate)
    args = ("review_test", ReviewDecision, "sys", "cache fixture")
    assert first.structured(*args).test_valid
    assert first.usage.total == 20
    assert [r["ok"] for r in first.call_log] == [False, True]
    assert sum(r["prompt_tokens"] + r["output_tokens"] for r in first.call_log) == 20
    second = fake_client(monkeypatch, lambda **kw: pytest.fail("cache miss"))
    second.token_budget = 0
    assert second.structured(*args).test_valid
    assert second.usage.total == 0 and second.call_log[-1]["cache_hit"]


def test_corrupt_cache_is_a_miss():
    path = llm_cache._dir() / "malformed.json"
    for data in (b"bad", b"[]", b'{"output":false}', b"\\xff"):
        path.write_bytes(data)
        assert llm_cache.get("malformed") is None


def _bundle(body="def test_step(): assert step(2) == 3", *, registered=True):
    path = "tests/test_asymmetric_filter.py"
    spec = dict(id="test-step", file=path, name="test_step", category="boundary",
                claim_ids=["step"], expected="3")
    return json.dumps(dict(files=[dict(path=path, content=body)], specs=[spec] if registered else []))


def test_incomplete_cached_and_fresh_responses_are_both_rejected(monkeypatch):
    # Sensor runs d1986cd18778 and f0017d3267a1: a corrected file alone cannot restore missing specs.
    args = ("generate_tests", TestBundle, "sys", "sensor fixture")
    key = llm_cache.make_key("gemini", "fake-model", args[0], "TestBundle", args[2], args[3], None)
    invalid = _bundle("@pytest.mark.cell\ndef:\n", registered=False)
    llm_cache.put(key, invalid, 1445, 305, args[0])
    prompts = []

    def generate(**kw):
        prompts.append(kw["contents"][0])
        assert llm_cache.get(key)["output"] == invalid
        return SimpleNamespace(text=_bundle(registered=len(prompts) > 1),
                               usage_metadata=SimpleNamespace(prompt_token_count=7, candidates_token_count=3))

    c = fake_client(monkeypatch, generate)
    assert c.structured(*args).specs[0].name == "test_step"
    assert len(prompts) == 2 and "nonempty specs" in prompts[1]
    assert c.usage.total == 20 and [e["ok"] for e in c.call_log] == [False, True]
    assert not any(e["cache_hit"] for e in c.call_log)
    reopened = fake_client(monkeypatch, lambda **kw: pytest.fail("valid replacement should be reused"))
    assert reopened.structured(*args).specs and reopened.call_log[0]["cache_hit"]


@pytest.mark.parametrize("body", ["def test_other(): pass", "# def test_step(): pass", '"""def test_step(): pass"""'])
def test_unmatched_test_specs_exhaust_bounded_retries_without_caching(monkeypatch, body):
    c = fake_client(monkeypatch, lambda **kw: SimpleNamespace(text=_bundle(body)))
    monkeypatch.setattr(llm_cache, "put", lambda *a: pytest.fail("incomplete response cached"))
    with pytest.raises(LLMError, match="Resume to retry"):
        c.structured("generate_tests", TestBundle, "sys", "missing test " + body)
    assert len(c.call_log) == 3 and not any(e["ok"] for e in c.call_log)


def test_registered_syntax_slip_can_still_be_corrected_before_freezing():
    assert TestBundle.model_validate_json(_bundle("def test_step():\n    assert step(2) == 3,\n")).specs


def test_verification_agent_recovers_from_placeholder_without_inventing_tests(monkeypatch):
    replies = iter([_bundle("def:\n", registered=False), _bundle()])
    client = fake_client(monkeypatch, lambda **kw: SimpleNamespace(text=next(replies)))
    paper = {"claims": [{"id": "step", "statement": "The update increments by one."}],
             "equations": [], "components": [], "missing_details": []}
    bundle, warnings = VerificationAgent(client).generate_tests(paper)
    assert not warnings and [s.name for s in bundle.specs] == ["test_step"]
    assert bundle.specs[0].claim_ids == ["step"]
    assert [call["ok"] for call in client.call_log] == [False, True]


def test_regeneration_reserves_remaining_budget(monkeypatch):
    c = fake_client(monkeypatch, lambda **kw: SimpleNamespace(text=_bundle(registered=False),
                    usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=100)))
    c.token_budget = 6100
    with pytest.raises(BudgetExceeded):
        c.structured("generate_tests", TestBundle, "sys", "test reservation")
    assert len(c.call_log) == 1 and c.usage.total == 200


def test_503_only_waits_between_attempts(monkeypatch):
    waits = []
    monkeypatch.setattr("app.services.llm_client.time.sleep", waits.append)

    def overloaded(**kw):
        exc = RuntimeError("high demand")
        exc.code = 503
        raise exc

    c = fake_client(monkeypatch, overloaded)
    with pytest.raises(LLMError, match="temporarily unavailable"):
        c.structured("generate_tests", TestBundle, "sys", "503 fixture")
    assert len(c.call_log) == 3 and waits == [3.0, 6.0]


def test_quota_stops_immediately_and_redacts(monkeypatch):
    def exhausted(**kwargs):
        exc = RuntimeError("fake-key")
        exc.code = 429
        raise exc

    c = fake_client(monkeypatch, exhausted)
    with pytest.raises(QuotaExhausted):
        c.structured("review_test", ReviewDecision, "system", "quota probe")
    assert len(c.call_log) == 1 and "fake-key" not in json.dumps(c.call_log)


@pytest.mark.parametrize("replacement,accepted", [
    ("def test_square(): assert square(3) == 9", True),
    ("def renamed(): assert True", False),
    (BAD_TEST, False),
    ("import socket\ndef test_square(): assert square(3) == 9", False),
])
def test_invalid_test_review_contract(replacement, accepted):
    class ScriptedReview:
        def structured(self, task, schema, system, prompt, context):
            assert task == "review_test" and BAD_TEST in prompt
            assert "def square(" not in prompt and "private implementation" not in prompt
            return schema(test_valid=False, reason="Three squared is nine, not six.",
                          files=[{"path": TEST_PATH, "content": replacement}])

    valid, reason, changed = VerificationAgent(ScriptedReview()).review_failing_test(
        {TEST_PATH: BAD_TEST}, [{"name": "test_square", "claim_ids": ["c"], "error": "assert 9 == 6"}],
        [{"id": "c", "statement": "square(x) returns x times x", "extra": "private implementation"}],
        "", ["test_square"])
    assert bool(changed) == accepted and not valid and reason
