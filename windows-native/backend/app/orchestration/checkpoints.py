"""One versioned JSON cursor per run in the existing SQLite records table.

A checkpoint describes the *next* step. No model objects or executable data are deserialized.
ProjectRepo.delete already removes all records belonging to a deleted run.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from sqlalchemy.exc import SQLAlchemyError

from ..database.repositories import RecordRepo
from ..database.session import session_scope
from .state import RunState

KIND = "workflow_checkpoint"
KEY = "current"
VERSION = 1
STEP_LIMIT = 80


class CheckpointError(Exception):
    pass


@dataclass
class Cursor:
    state: RunState
    next_node: str | None
    provider: str
    model: str | None
    steps: int = 0
    version: int = VERSION

    def save(self, db) -> None:
        RecordRepo(db).put(self.state["run_id"], KIND, KEY, asdict(self))

    @classmethod
    def load(cls, db, run_id, provider, model, nodes):
        raw = RecordRepo(db).get(run_id, KIND, KEY)
        if raw is None:
            return None
        if not isinstance(raw, dict) or raw.get("version") != VERSION:
            raise CheckpointError("Unsupported checkpoint format")
        try:
            cursor = cls(**raw)
        except TypeError as exc:
            raise CheckpointError("Incomplete checkpoint") from exc
        if (not isinstance(cursor.state, dict) or cursor.state.get("run_id") != run_id
                or type(cursor.steps) is not int or not 0 <= cursor.steps <= STEP_LIMIT
                or not isinstance(cursor.next_node, str) or cursor.next_node not in nodes):
            raise CheckpointError("Invalid or terminal checkpoint")
        if (cursor.provider, cursor.model) != (provider, model):
            raise CheckpointError("Resume with the same provider and model to preserve evidence")
        return cursor


def available() -> bool:
    try:
        with session_scope() as db:
            db.connection().exec_driver_sql("SELECT 1 FROM records LIMIT 1")
        return True
    except SQLAlchemyError:
        return False
