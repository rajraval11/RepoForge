"""Agent 4: Experiment design and diagnosis. Designs controlled, pre-registered experiments; execution is done in the sandbox."""
from __future__ import annotations

import json

from ..schemas.agent_io import ExperimentPlan, ExperimentPlanLLM
from ..schemas.assumption import Assumption
from ..schemas.experiment import ExperimentSpec
from ..services import sandbox_env as senv
from ..services.llm_client import LLMClient
from . import load_prompt
from .context import view_for_experiments


class ExperimentationAgent:
    def __init__(self, llm: LLMClient):
        self.llm = llm
        self.paper_note = ""
        # Exact sandbox libraries; the executor replaces this with what the sandbox image reports. Historical Gemini run
        # e884f8439f55 wrote a torch experiment for a torch-free image, and the crash repair (which did not know the
        # library list) kept torch, so the experiment never ran.
        self.sandbox_note = senv.prompt_block(senv.PINNED, senv.PINNED_PYTHON, "experiment scripts")

    def design(self, u: dict, assumptions: list[Assumption], has_dataset: bool) -> ExperimentPlan:
        plan = self.llm.structured("design_experiments", ExperimentPlanLLM, load_prompt("experiments"),
                                   self.sandbox_note + self.paper_note + "\n\nDesign pre-registered experiments:\n"
                                   + view_for_experiments(u, [a.model_dump() for a in assumptions], has_dataset),
                                   context={"algorithm_id": u.get("algorithm_id"), "understanding": u})
        specs, seen = [], set()
        for d in plan.specs:
            if d.id in seen or not d.varied.values:
                continue
            seen.add(d.id)
            specs.append(d.to_spec())
        return ExperimentPlan(specs=specs, scripts=plan.scripts)

    def repair_script(self, path: str, script: str, log: str, spec: ExperimentSpec) -> tuple[str | None, str]:
        """One bounded attempt to repair a crashed experiment script. Returns (new content or None, root cause)."""
        from ..schemas.agent_io import CodeBundle
        contract = load_prompt("experiments")
        prompt = (f"{self.sandbox_note}{self.paper_note}\n\nScript contract:\n{contract[contract.find('EXACT SCRIPT CONTRACT'):]}\n\nExperiment: {spec.id} kind={spec.kind} "
                  f"varied={spec.varied} controlled={spec.controlled} primary_metric={spec.primary_metric}\n"
                  f"Crash log:\n{log[-2500:]}\n\n--- {path} ---\n{script}")
        res = self.llm.structured("repair_experiment", CodeBundle, load_prompt("fix_experiment"), prompt, context={"log": log})
        new = next((f.content for f in res.files if f.path == path and f.content != script), None)
        return new, res.notes

    @staticmethod
    def prioritise(specs: list[ExperimentSpec], assumptions: list[Assumption]) -> list[ExperimentSpec]:
        """Assumption risk first, then explicit priority. Deterministic and fixed before any result exists."""
        risk = {a.id: {"high": 3, "medium": 2, "low": 1}.get(a.risk_level, 0) for a in assumptions}

        def score(s: ExperimentSpec) -> int:
            # assumption risk dominates (high=30, medium=20, low=10); experiments that test a paper-reported value
            # under a comparable protocol rank between high and medium risk (25); then the declared priority.
            base = risk.get(s.assumption_id, 0) * 10
            if s.comparison_valid and s.reported_metrics:
                base = max(base, 25)
            return base + s.priority

        return sorted(specs, key=lambda s: (-score(s), s.id))
