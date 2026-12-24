from __future__ import annotations

from pydantic import BaseModel


class Assumption(BaseModel):
    id: str
    description: str
    source_evidence: str | None
    chosen_interpretation: str
    alternatives: list[str]
    risk_level: str
    status: str  # registered | investigating | investigated | not_investigated
    experiment_ids: list[str]
    observed_impact: str | None
    uncertainty: str | None
