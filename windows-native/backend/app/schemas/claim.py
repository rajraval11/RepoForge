from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Verdict(str, Enum):
    supported = "supported"
    contradicted_under_tested_conditions = "contradicted_under_tested_conditions"
    partially_supported = "partially_supported"
    inconclusive = "inconclusive"
    not_tested = "not_tested"


class Claim(BaseModel):
    id: str
    statement: str
    source_page: int
    source_excerpt: str
    equation_ids: list[str] = []
    implementation_paths: list[str] = []
    test_ids: list[str] = []
    experiment_ids: list[str] = []
    verdict: Verdict = Verdict.not_tested
    explanation: str | None = None


class GraphNode(BaseModel):
    id: str
    type: str  # source | claim | equation | component | file | test | experiment | assumption | verdict
    label: str
    data: dict[str, Any] = {}


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    relationship: str


class Graph(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


# ----------------------------------------------------------------- structured outputs of Agent 1
class Equation(BaseModel):
    id: str
    text: str
    source_page: int
    description: str | None = None
    sympy_repr: str | None = None


class Component(BaseModel):
    id: str
    name: str
    description: str
    equation_ids: list[str] = []
    file: str  # e.g. reproduction/adam.py
    signature: str  # public interface the implementation must satisfy


class MissingDetail(BaseModel):
    id: str
    parameter: str
    description: str
    source_evidence: str | None  # quotation showing the detail is absent/ambiguous, or null
    chosen_interpretation: str
    alternatives: list[str]
    risk_level: str = Field(pattern="^(low|medium|high)$")


class ReportedResult(BaseModel):
    id: str
    metric: str
    value: float | None
    context: str
    source_page: int
    source_excerpt: str


class PaperUnderstanding(BaseModel):
    algorithm_id: str | None
    title: str | None
    scope: str = "component_level"
    equations: list[Equation]
    claims: list[Claim]
    components: list[Component]
    missing_details: list[MissingDetail]
    datasets: list[str] = []
    metrics: list[str] = []
    reported_results: list[ReportedResult] = []
    warnings: list[str] = []
    requirements: list[str] = []
