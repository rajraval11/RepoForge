import pytest

from app.agents.reference_kb import SPECS, adam
from app.schemas.agent_io import (CodeBundle, ExperimentDesign, ExperimentPlanLLM, ImplementationPlan, RepairDecision,
                                  TestBundle, VerdictExplanations)
from app.schemas.claim import PaperUnderstanding

LLM_FACING = [PaperUnderstanding, TestBundle, ImplementationPlan, CodeBundle, RepairDecision, ExperimentPlanLLM, VerdictExplanations]


@pytest.mark.parametrize("model", LLM_FACING, ids=lambda m: m.__name__)
def test_llm_facing_schemas_are_accepted_by_the_gemini_sdk(model):
    """Gemini's Developer API rejects free-form dicts (additionalProperties); catch regressions offline."""
    genai = pytest.importorskip("google.genai")
    from google.genai import _transformers as tr
    import asyncio
    import httpx

    def reject_request(request):
        pytest.fail("Schema validation must never send a network request")

    # Give both SDK clients an offline transport so machine-specific proxy
    # dependencies cannot affect a purely local schema transformation.
    transport = httpx.MockTransport(reject_request)
    with httpx.Client(transport=transport) as sync:
        asynchronous = httpx.AsyncClient(transport=transport)
        try:
            options = genai.types.HttpOptions(httpx_client=sync, httpx_async_client=asynchronous)
            with genai.Client(api_key="offline-check-not-a-real-key", http_options=options) as client:
                tr.t_schema(client._api_client, model)
        finally:
            asyncio.run(asynchronous.aclose())


def test_experiment_design_round_trips_to_internal_spec():
    reported = {"rep-adam-first-step": 1.0}
    for raw in adam.design_experiments(reported):
        d = ExperimentDesign.from_spec(raw)
        spec = d.to_spec()
        assert spec.id == raw["id"] and spec.kind == raw["kind"] and spec.varied == raw["varied"]
        assert spec.controlled == raw["controlled"] and spec.reported_metrics == raw["reported_metrics"]
        assert spec.comparison_valid == raw["comparison_valid"] and spec.tolerance == 0.1
    steps = ExperimentDesign.from_spec(adam.design_experiments({})[1]).to_spec()
    assert isinstance(steps.controlled["steps"], int)  # 200.0 from the LLM schema becomes an int for range()


def test_every_reference_algorithm_designs_valid_experiments():
    for aid, spec in SPECS.items():
        assert spec["experiment_script"][0].startswith("experiments/")
