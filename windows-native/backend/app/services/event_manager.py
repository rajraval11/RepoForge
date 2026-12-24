"""Persistent event log (source for SSE). Events are stored first, streamed second."""
from __future__ import annotations

from ..database.repositories import EventRepo
from ..database.session import session_scope
from ..models import EventRow
from ..schemas.event import Event

TERMINAL = {"run_completed", "run_failed", "run_cancelled"}

# Never emit anything that looks like a credential.
_SECRET_MARKERS = ("api_key", "apikey", "authorization", "bearer ")


def _scrub(text: str) -> str:
    low = text.lower()
    return "[redacted]" if any(m in low for m in _SECRET_MARKERS) else text


def emit(run_id: str, type_: str, message: str, *, stage: str | None = None, payload: dict | None = None) -> dict:
    with session_scope() as db:
        row = EventRepo(db).add(run_id, type_, stage, _scrub(message), payload)
        return to_event(row).model_dump(mode="json")


def to_event(row: EventRow) -> Event:
    return Event(id=row.id, run_id=row.run_id, type=row.type, stage=row.stage, message=row.message,
                 timestamp=row.timestamp, payload=row.payload or {})
