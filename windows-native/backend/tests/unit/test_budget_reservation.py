"""Token budget reservation: a Gemini call that could exceed the run budget is never sent."""
from types import SimpleNamespace

import pytest

from app.schemas.agent_io import ImplementationPlan
from app.services import llm_client
from app.services.llm_client import BudgetExceeded, GeminiClient


class _Models:
    def __init__(self):
        self.calls = 0

    def generate_content(self, **kw):
        self.calls += 1
        um = SimpleNamespace(prompt_token_count=100, candidates_token_count=50, thoughts_token_count=0)
        return SimpleNamespace(usage_metadata=um, parsed=None,
                               text='{"summary":"s","steps":[],"files":[],"assumption_choices":[]}')


def _client(budget, tmp_path, monkeypatch):
    monkeypatch.setattr(llm_client, "get_settings", llm_client.get_settings)
    settings = SimpleNamespace(gemini_model="m", gemini_api_key="k", llm_cache=False, gemini_request_timeout_ms=1000)
    c = GeminiClient.__new__(GeminiClient)
    llm_client.LLMClient.__init__(c, token_budget=budget)
    c.model, c.secret, c.use_cache = settings.gemini_model, "k", False
    c._client = SimpleNamespace(models=_Models())
    return c


def test_call_that_could_overshoot_is_not_sent(tmp_path, monkeypatch):
    c = _client(budget=1000, tmp_path=tmp_path, monkeypatch=monkeypatch)  # 'plan' reserves 1500 output tokens
    with pytest.raises(BudgetExceeded):
        c.structured("plan", ImplementationPlan, "sys", "prompt")
    assert c._client.models.calls == 0 and c.usage.total == 0


def test_call_within_reservation_is_sent_and_accounted(tmp_path, monkeypatch):
    c = _client(budget=10_000, tmp_path=tmp_path, monkeypatch=monkeypatch)
    c.structured("plan", ImplementationPlan, "sys", "prompt")
    assert c._client.models.calls == 1 and c.usage.total == 150


def test_retry_rechecks_remaining_tokens(tmp_path, monkeypatch):
    c = _client(1600, tmp_path, monkeypatch)
    models = c._client.models
    original = models.generate_content

    def invalid(**kwargs):
        response = original(**kwargs)
        response.text = "{}"
        return response

    monkeypatch.setattr(models, "generate_content", invalid)
    with pytest.raises(BudgetExceeded):
        c.structured("plan", ImplementationPlan, "sys", "prompt")
    assert models.calls == 1 and c.usage.total == 150


def test_strict_benchmark_reserves_input_and_schema(tmp_path, monkeypatch):
    c = _client(1700, tmp_path, monkeypatch)
    c.strict_text_budget = True
    with pytest.raises(BudgetExceeded):
        c.structured("plan", ImplementationPlan, "sys", "prompt")
    assert c._client.models.calls == 0
