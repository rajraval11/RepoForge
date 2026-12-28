"""Cloud-only anonymous ownership and atomic quotas for one persistent SQLite deployment."""
from __future__ import annotations

import os
import time
from contextvars import ContextVar

from sqlalchemy import text

from ..api.errors import ApiError
from ..database.session import session_scope

visitor = ContextVar("visitor", default=None)
MAX_TOKENS = 50_000
DAY_TOKENS = 150_000
DAY_CALLS = 60
RUN_CALLS = 12


def enabled():
    return os.environ.get("RF_PUBLIC") == "1"


def init():
    with session_scope() as db:
        db.execute(text("CREATE TABLE IF NOT EXISTS public_owners (project TEXT PRIMARY KEY, owner TEXT NOT NULL)"))
        db.execute(text("CREATE INDEX IF NOT EXISTS owner_lookup ON public_owners(owner)"))
        db.execute(text("CREATE TABLE IF NOT EXISTS public_usage (bucket TEXT PRIMARY KEY, used INTEGER NOT NULL)"))


def actor():
    value = visitor.get()
    if not value:
        raise ApiError(401, "SESSION_REQUIRED", "Reopen the ReproForge link to start a new browser session.")
    return value


def own_project(db, pid):
    if enabled():
        db.execute(text("INSERT INTO public_owners VALUES (:p,:o)"), {"p": pid, "o": actor()[0]})


def visible_projects(db, projects):
    if not enabled():
        return projects
    ids = set(db.scalars(text("SELECT project FROM public_owners WHERE owner=:o"), {"o": actor()[0]}))
    return [p for p in projects if p.id in ids]


def owns(owner, kind, identifier):
    sql = ("SELECT 1 FROM public_owners WHERE project=:id AND owner=:owner" if kind == "projects" else
           "SELECT 1 FROM runs JOIN public_owners ON runs.project_id=public_owners.project "
           "WHERE runs.id=:id AND owner=:owner")
    with session_scope() as db:
        return bool(db.scalar(text(sql), {"id": identifier, "owner": owner}))


def _change(db, bucket, delta):
    # An upsert takes the SQLite write lock before the counter is inspected.
    return db.scalar(text("INSERT INTO public_usage VALUES (:k,:n) ON CONFLICT(bucket) DO UPDATE "
                          "SET used=used+excluded.used RETURNING used"), {"k": bucket, "n": delta})


def _day():
    return str(int(time.time()) // 86400)


def limit(db, action, personal, shared):
    user, network = actor()
    for scope, maximum in [(user, personal), (network, personal), ("all", shared)]:
        if _change(db, f"{_day()}:{action}:{scope}", 1) > maximum:
            msg = (f"The shared daily limit of {maximum} {action} has been reached." if scope == "all" else
                   f"This browser or network has reached its daily limit of {maximum} {action}.")
            raise ApiError(429, "DAILY_LIMIT", msg + " Please try again after 00:00 UTC.")


def _paused(db, day):
    return db.scalar(text("SELECT 1 FROM public_usage WHERE bucket=:key"), {"key": day + ":paused"})


def admit_run(db, cfg):
    if not enabled():
        return
    cfg["max_tokens"] = min(MAX_TOKENS, cfg["max_tokens"])
    cfg["max_runtime_seconds"] = min(600, cfg["max_runtime_seconds"])
    cfg["max_repair_iterations"] = min(3, cfg["max_repair_iterations"])
    cfg["max_experiments"] = min(3, cfg["max_experiments"])
    # The API commits these debits together with creating or resuming a run.
    limit(db, "starts or resumes", 2, 10)
    day = _day()
    if _paused(db, day) or any((db.scalar(text("SELECT used FROM public_usage WHERE bucket=:k"),
                                            {"k": day + suffix}) or 0) >= cap
                               for suffix, cap in [(":calls", DAY_CALLS), (":tokens", DAY_TOKENS)]):
        raise ApiError(429, "DAILY_LIMIT", "Gemini is paused until the daily limit resets at 00:00 UTC.")
    active = db.execute(text("SELECT owner FROM runs JOIN public_owners ON runs.project_id=public_owners.project "
                             "WHERE runs.status IN ('queued','running')")).scalars().all()
    if len(active) >= 2 or actor()[0] in active:
        raise ApiError(429, "BUSY", "The lab is busy. Wait for an active run to finish and try again.")


def reserve(run_id, estimate):
    """Charge retries, even after restart. Keep the reservation for failures with unknown usage."""
    from .llm_client import BudgetExceeded
    day = _day()
    with session_scope() as db:
        if not run_id or _change(db, "run:" + run_id, 1) > RUN_CALLS:
            raise BudgetExceeded("The public limit of 12 Gemini attempts per run was reached.")
        if (_paused(db, day) or _change(db, day + ":calls", 1) > DAY_CALLS or
                _change(db, day + ":tokens", estimate) > DAY_TOKENS):
            raise BudgetExceeded("Insufficient shared Gemini allowance. The daily limit resets at 00:00 UTC.")
    return day, estimate


def settle(reservation, actual):
    day, estimate = reservation
    if actual > 0:
        with session_scope() as db:
            _change(db, day + ":tokens", actual - estimate)


def pause():
    with session_scope() as db:
        _change(db, _day() + ":paused", 1)
