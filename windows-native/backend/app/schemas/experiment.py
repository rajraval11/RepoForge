from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class Experiment(BaseModel):
    id: str
    hypothesis: str
    configuration: dict[str, Any]
    dataset: str | None
    seed: int | None
    status: str  # planned | running | completed | failed | skipped
    metrics: dict[str, Any] | None
    reported_metrics: dict[str, Any] | None
    comparison_valid: bool | None
    runtime_seconds: float | None
    logs: str | None
    conclusion: str | None


class ExperimentSpec(BaseModel):
    """Predefined (pre-registered) experiment design. Produced BEFORE any result is seen."""

    id: str
    hypothesis: str
    assumption_id: str | None = None
    claim_ids: list[str] = []
    script: str  # relative path in the workspace
    varied: dict[str, list[Any]] = {}  # parameter -> values (the only thing allowed to change)
    controlled: dict[str, Any] = {}  # held fixed
    seeds: list[int] = [0, 1, 2]
    dataset: str | None = None
    primary_metric: str
    reported_metrics: dict[str, Any] | None = None
    comparison_valid: bool | None = None
    comparison_note: str | None = None
    priority: int = 0
    kind: str = "default"  # which routine of the experiment script to run (cfg["experiment"])
    tolerance: float = 0.1  # pre-registered relative tolerance for comparison with reported values
