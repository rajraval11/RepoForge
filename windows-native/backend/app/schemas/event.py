from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel


class EventType(str, Enum):
    stage_changed = "stage_changed"
    log = "log"
    artifact_created = "artifact_created"
    test_completed = "test_completed"
    experiment_completed = "experiment_completed"
    run_completed = "run_completed"
    run_failed = "run_failed"
    run_cancelled = "run_cancelled"


class Event(BaseModel):
    id: str
    run_id: str
    type: EventType
    stage: str | None
    message: str
    timestamp: str
    payload: dict[str, Any] = {}
