from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class TestResult(BaseModel):
    __test__ = False  # not a pytest class

    id: str
    name: str
    category: str  # mathematical | boundary | property | differential | stability | mutation
    claim_ids: list[str]
    status: str  # passed | failed | error | skipped
    expected: str | None
    actual: str | None
    duration_ms: float | None
    error: str | None


class TestSpec(BaseModel):
    """Metadata for an independently generated test function (the code lives in a frozen test file)."""

    __test__ = False

    id: str
    name: str  # pytest function name
    file: str
    category: str
    claim_ids: list[str]
    expected: str
