"""Agent 2: Implementation. Plans (deterministically), generates and repairs code. Never sees the independent test source."""
from __future__ import annotations

from ..schemas.agent_io import AssumptionChoice, CodeBundle, ImplementationPlan, RepairDecision, SourceFile
from ..services.llm_client import LLMClient
from . import load_prompt
from .context import compact, view_for_code


class ImplementationAgent:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    def plan(self, u: dict) -> ImplementationPlan:
        """Deterministic: the plan is a pure function of the structured requirements, so no LLM call (and no tokens) is spent."""
        comps = u.get("components", [])
        return ImplementationPlan(
            summary="Implement " + "; ".join(f"{c['name']} in {c['file']}" for c in comps) + " from the extracted equations.",
            steps=["Implement each equation as a pure NumPy function with the exact public signature",
                   "Validate inputs as the requirements specify and document assumption ids in docstrings",
                   "Use numerically stable formulations; no I/O, network or dynamic code",
                   "Keep experiment code in experiments/, separate from reproduction/"],
            files=[c["file"] for c in comps],
            assumption_choices=[AssumptionChoice(assumption_id=d["id"], choice=d["chosen_interpretation"])
                                for d in u.get("missing_details", [])])

    def generate(self, u: dict, plan: ImplementationPlan) -> CodeBundle:
        prompt = "Generate the implementation files for:\n" + view_for_code(u)
        return self.llm.structured("generate_code", CodeBundle, load_prompt("implementation"), prompt,
                                   context={"algorithm_id": u.get("algorithm_id"), "understanding": u})

    def repair(self, u: dict, current_files: dict[str, str], failures: list[dict], diagnosis: dict, attempt: int) -> RepairDecision:
        fail = [{"test": f["name"], "expected": f["expected"], "actual": (f["actual"] or "")[:200], "error": (f.get("error") or "")[:400]}
                for f in failures[:8]]
        files_txt = "\n".join(f"--- {p} ---\n{c}" for p, c in current_files.items() if c.strip())
        prompt = (f"Repair attempt {attempt}. Diagnosis: {diagnosis['category']} - {diagnosis['summary'][:200]}\n"
                  f"Failing tests (sandbox evidence): {compact(fail)}\nCurrent files:\n{files_txt}\nRequirements: {view_for_code(u)}")
        return self.llm.structured("repair_code", RepairDecision, load_prompt("implementation"), prompt,
                                   context={"algorithm_id": u.get("algorithm_id"), "failing_tests": [f["name"] for f in failures],
                                            "diagnosis": diagnosis})

    @staticmethod
    def as_files(bundle: CodeBundle | RepairDecision) -> list[SourceFile]:
        return list(bundle.files)
