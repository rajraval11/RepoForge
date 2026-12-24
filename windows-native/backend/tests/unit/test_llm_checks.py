"""Offline protocol tests. No network, generated source execution or real credentials."""
import json
import sys
from types import SimpleNamespace

import pytest

from app.agents.verification import VerificationAgent
from app.schemas.agent_io import ReviewDecision
from app.services import llm_cache
from app.services.llm_client import GeminiClient, LLMClient, QuotaExhausted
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
