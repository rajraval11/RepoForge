from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class RunStatus(str, Enum):
    queued = "queued"
    running = "running"
    completed = "completed"
    partial = "partial"
    failed = "failed"
    cancelled = "cancelled"


class Stage(str, Enum):
    extracting = "extracting"
    planning = "planning"
    implementing = "implementing"
    testing = "testing"
    debugging = "debugging"
    experimenting = "experimenting"
    verifying = "verifying"
    reporting = "reporting"


class RunCreate(BaseModel):
    max_runtime_seconds: int = Field(default=600, ge=30, le=3600)
    max_repair_iterations: int = Field(default=3, ge=0, le=10)
    max_experiments: int = Field(default=5, ge=0, le=20)
    max_tokens: int = Field(default=50000, ge=1000, le=2_000_000)
    objective: str | None = Field(default=None, max_length=4000)


class RunError(BaseModel):
    code: str
    message: str
    details: dict | None = None


class Run(BaseModel):
    id: str
    project_id: str
    status: RunStatus
    stage: Stage | None
    progress: float
    config: dict
    usage: dict
    provider: str | None
    error: RunError | None
    summary: dict | None
    created_at: str
    updated_at: str
    started_at: str | None
    finished_at: str | None
