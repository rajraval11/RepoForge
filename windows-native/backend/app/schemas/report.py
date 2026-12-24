from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class Report(BaseModel):
    run_id: str
    project_id: str
    generated_at: str
    run_status: str
    scope: str
    title: str | None
    provider: dict[str, Any]
    summary: dict[str, Any]
    claims: list[dict[str, Any]]
    tests: list[dict[str, Any]]
    experiments: list[dict[str, Any]]
    assumptions: list[dict[str, Any]]
    mutation: dict[str, Any] | None
    diagnoses: list[dict[str, Any]]
    test_runs: list[dict[str, Any]]
    repairs: list[dict[str, Any]]
    test_amendments: list[dict[str, Any]]
    environment: dict[str, Any]
    seeds: dict[str, Any]
    limitations: list[str]
    reproduction_instructions: list[str]
