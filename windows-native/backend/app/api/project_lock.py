"""Serialises state-changing operations per project inside the API process.

Sync FastAPI endpoints run on a thread pool, so two requests for the same project can interleave between "is a run
active?" and "create the run". This lock closes that window in-process; the partial unique index
uq_runs_one_active_per_project closes it at the database level (also across processes).
"""
from __future__ import annotations

import threading
from contextlib import contextmanager

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Run
from ..models.run import ACTIVE_STATUSES
from .errors import ApiError

_guard = threading.Lock()
_locks: dict[str, threading.Lock] = {}


@contextmanager
def project_lock(project_id: str):
    with _guard:
        lock = _locks.setdefault(project_id, threading.Lock())
    with lock:
        yield


def active_run(db: Session, project_id: str, *, exclude: str | None = None) -> Run | None:
    q = db.query(Run).filter(Run.project_id == project_id, Run.status.in_(ACTIVE_STATUSES))
    if exclude:
        q = q.filter(Run.id != exclude)
    return q.first()


def reject_if_active(db: Session, project_id: str, run_manager, what: str, *, exclude: str | None = None) -> None:
    """409 RUN_ACTIVE if any run of the project is queued/running or still has a live worker."""
    from ..database.repositories import RunRepo

    r = active_run(db, project_id, exclude=exclude)
    if r is None:
        r = next((x for x in RunRepo(db).for_project(project_id) if x.id != exclude and run_manager.is_active(x.id)), None)
    if r is not None:
        raise ApiError(409, "RUN_ACTIVE", f"{what} while run {r.id} is active; cancel it or wait for it to finish",
                       {"active_run_id": r.id})


def commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        if "uq_runs_one_active_per_project" in str(e.orig) or "runs.project_id" in str(e.orig):
            raise ApiError(409, "RUN_ACTIVE", "This project already has an active run") from None
        raise
