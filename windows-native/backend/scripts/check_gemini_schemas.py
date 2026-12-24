"""Offline check: can each structured-output schema be converted by the google-genai SDK (no network call)?"""
from google import genai
from google.genai import _transformers as tr

from app.schemas.agent_io import (CodeBundle, ExperimentPlanLLM, ImplementationPlan, RepairDecision, TestBundle,
                                  VerdictExplanations)
from app.schemas.claim import PaperUnderstanding

client = genai.Client(api_key="offline-check-not-a-real-key")
for model in (PaperUnderstanding, TestBundle, ImplementationPlan, CodeBundle, RepairDecision, ExperimentPlanLLM, VerdictExplanations):
    try:
        s = tr.t_schema(client._api_client, model)
        print("OK  ", model.__name__)
    except Exception as e:
        print("FAIL", model.__name__, type(e).__name__, str(e)[:200])
