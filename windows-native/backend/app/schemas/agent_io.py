"""Structured-output schemas exchanged with the LLM (Gemini response_schema) or the offline provider.

LLM-facing models must avoid free-form dicts (`additionalProperties`), which the Gemini Developer API rejects.
Internal richer models (ExperimentSpec, ExperimentPlan) are produced from the flat LLM-facing ones.
"""
from __future__ import annotations

import ast
import re

from pydantic import BaseModel, model_validator

from .experiment import ExperimentSpec
from .test_result import TestSpec


class SourceFile(BaseModel):
    path: str
    content: str
    rationale: str = ""


class AssumptionChoice(BaseModel):
    assumption_id: str
    choice: str


class ImplementationPlan(BaseModel):
    summary: str
    steps: list[str]
    files: list[str]
    assumption_choices: list[AssumptionChoice] = []


class CodeBundle(BaseModel):
    files: list[SourceFile]
    notes: str = ""


class TestBundle(BaseModel):
    __test__ = False
    files: list[SourceFile]
    specs: list[TestSpec]

    def test_functions(self) -> set[tuple[str, str]]:
        """Find declared pytest functions without importing or executing generated code."""
        found = set()
        for f in self.files:
            name = f.path.rsplit("/", 1)[-1]
            if not (f.path.startswith("tests/") and name.endswith(".py")
                    and (name.startswith("test_") or name.endswith("_test.py"))):
                continue
            try:
                tree = ast.parse(f.content)
            except (SyntaxError, ValueError, RecursionError):
                # A named test with a syntax slip can still use the pre-freeze correction.
                names = re.findall(r"(?m)^[ \t]*def[ \t]+(test\w*)[ \t]*\(", f.content)
            else:
                nodes = tree.body + [n for cls in tree.body if isinstance(cls, ast.ClassDef)
                                     and cls.name.startswith("Test") for n in cls.body]
                names = [n.name for n in nodes if isinstance(n, ast.FunctionDef) and n.name.startswith("test")]
            found.update((f.path, n) for n in names)
        return found

    @model_validator(mode="after")
    def require_registered_test(self) -> TestBundle:
        # Both freshly generated responses and previous cache entries pass through here.
        functions = self.test_functions()
        if not any((s.file, s.name) in functions for s in self.specs):
            raise ValueError("No matching independent tests. Return complete tests/test_*.py files "
                             "and nonempty specs with the exact file and function name for each test.")
        return self


class NamedValue(BaseModel):
    name: str
    value: float


class NamedValues(BaseModel):
    name: str
    values: list[float]


class ExperimentDesign(BaseModel):
    """Flat, schema-friendly description of a pre-registered experiment (one varied parameter)."""

    id: str
    kind: str
    hypothesis: str
    assumption_id: str | None = None
    claim_ids: list[str] = []
    script: str
    varied: NamedValues
    controlled: list[NamedValue] = []
    seeds: list[int] = [0, 1, 2]
    dataset: str | None = None
    primary_metric: str
    reported_metric_name: str | None = None
    reported_metric_value: float | None = None
    comparison_valid: bool | None = None
    comparison_note: str | None = None
    priority: int = 0
    tolerance: float = 0.1

    def to_spec(self) -> ExperimentSpec:
        def clean(x: float):
            return int(x) if float(x).is_integer() and abs(x) < 1e15 else x

        rep = ({self.reported_metric_name: self.reported_metric_value}
               if self.reported_metric_name and self.reported_metric_value is not None else None)
        return ExperimentSpec(
            id=self.id, kind=self.kind, hypothesis=self.hypothesis, assumption_id=self.assumption_id, claim_ids=self.claim_ids,
            script=self.script, varied={self.varied.name: [clean(v) for v in self.varied.values]},
            controlled={c.name: clean(c.value) for c in self.controlled}, seeds=self.seeds, dataset=self.dataset,
            primary_metric=self.primary_metric, reported_metrics=rep,
            comparison_valid=self.comparison_valid, comparison_note=self.comparison_note, priority=self.priority,
            tolerance=self.tolerance)

    @classmethod
    def from_spec(cls, s: dict) -> "ExperimentDesign":
        (pname, values), = s["varied"].items()
        rep = s.get("reported_metrics") or {}
        (rn, rv), = rep.items() if rep else [(None, None)]
        return cls(id=s["id"], kind=s.get("kind", "default"), hypothesis=s["hypothesis"], assumption_id=s.get("assumption_id"),
                   claim_ids=s.get("claim_ids", []), script=s["script"], varied=NamedValues(name=pname, values=[float(v) for v in values]),
                   controlled=[NamedValue(name=k, value=float(v)) for k, v in (s.get("controlled") or {}).items()],
                   seeds=s.get("seeds", [0, 1, 2]), dataset=s.get("dataset"), primary_metric=s["primary_metric"],
                   reported_metric_name=rn, reported_metric_value=rv, comparison_valid=s.get("comparison_valid"),
                   comparison_note=s.get("comparison_note"), priority=s.get("priority", 0), tolerance=s.get("tolerance", 0.1))


class ExperimentPlanLLM(BaseModel):
    specs: list[ExperimentDesign]
    scripts: list[SourceFile]


class ExperimentPlan(BaseModel):
    """Internal form after conversion (never sent to the LLM)."""

    specs: list[ExperimentSpec]
    scripts: list[SourceFile]


class ClaimExplanation(BaseModel):
    claim_id: str
    explanation: str


class VerdictExplanations(BaseModel):
    items: list[ClaimExplanation]
    weak_test_notes: list[str] = []


class RepairDecision(BaseModel):
    root_cause: str
    files: list[SourceFile]
    notes: str = ""
    test_suspect: bool = False  # implementation already matches the requirements; the failing test asserts more than the paper implies
    test_suspect_reason: str = ""


class ReviewDecision(BaseModel):
    test_valid: bool  # True: the test faithfully encodes the paper's claim, so the implementation must change
    reason: str
    files: list[SourceFile] = []
