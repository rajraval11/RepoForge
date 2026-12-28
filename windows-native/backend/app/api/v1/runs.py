from __future__ import annotations

from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from ...database.repositories import ProjectRepo, RunRepo
from ...database.session import get_db, utcnow_iso
from ...orchestration.graph import run_manager
from ...schemas.run import Run, RunCreate
from ...services.event_manager import emit
from ...services.public_access import admit_run
from ...utils.storage import paper_path
from ..deps import project_or_404, run_or_404, run_out
from ..errors import ApiError
from ..project_lock import commit_or_conflict, project_lock, reject_if_active

router = APIRouter(tags=["execution"])
TERMINAL = {"completed", "partial", "failed", "cancelled"}


def _require_orchestration():
    if not run_manager.available():
        raise ApiError(503, "ORCHESTRATION_UNAVAILABLE", "SQLite checkpoint storage is unavailable")


@router.post("/projects/{project_id}/runs", response_model=Run, status_code=201)
def create_run(project_id: str, body: RunCreate | None = Body(default=None), db: Session = Depends(get_db)):
    p = project_or_404(db, project_id)
    with project_lock(project_id):
        if not p.paper_filename or not paper_path(project_id).exists():
            raise ApiError(409, "PAPER_REQUIRED", "Upload a paper before starting a run")
        reject_if_active(db, p.id, run_manager, "A new run cannot start")
        _require_orchestration()
        body = body or RunCreate()
        cfg = body.model_dump()
        cfg["objective"] = body.objective or p.objective
        admit_run(db, cfg)
        run = RunRepo(db).create(p.id, cfg)
        ProjectRepo(db).touch(p, latest_run_id=run.id, status="queued")
        commit_or_conflict(db)  # the worker thread must see the committed rows; the unique index rejects a racing twin
        emit(run.id, "log", "Run queued", stage=None)
        run_manager.submit(run.id)
    return run_out(run)


@router.get("/projects/{project_id}/runs", response_model=list[Run])
def list_runs(project_id: str, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    return [run_out(r) for r in RunRepo(db).for_project(project_id)]


@router.get("/runs/{run_id}", response_model=Run)
def get_run(run_id: str, db: Session = Depends(get_db)):
    return run_out(run_or_404(db, run_id))


@router.post("/runs/{run_id}/cancel", response_model=Run)
def cancel_run(run_id: str, db: Session = Depends(get_db)):
    r = run_or_404(db, run_id)
    if r.status in TERMINAL:
        raise ApiError(409, "RUN_NOT_ACTIVE", f"Run is already {r.status}")
    RunRepo(db).update(r, cancel_requested=1)
    if not run_manager.is_active(r.id):  # nothing is executing it (e.g. orphaned): finalise immediately
        RunRepo(db).update(r, status="cancelled", finished_at=utcnow_iso())
        ProjectRepo(db).touch(ProjectRepo(db).get(r.project_id), status="cancelled")
        db.commit()
        emit(r.id, "run_cancelled", "Run cancelled before execution resumed", stage=r.stage)
    else:
        db.commit()  # make cancellation visible before emitting the event in a separate session
        emit(r.id, "log", "Cancellation requested; stopping at the next safe point", stage=r.stage)
    return run_out(r)


@router.post("/runs/{run_id}/resume", response_model=Run)
def resume_run(run_id: str, db: Session = Depends(get_db)):
    r = run_or_404(db, run_id)
    with project_lock(r.project_id):
        db.refresh(r)  # re-read under the lock: a concurrent request may have changed it
        if r.status not in ("failed", "cancelled"):
            raise ApiError(409, "RUN_NOT_RESUMABLE", f"Only failed or cancelled runs can be resumed (status: {r.status})")
        if run_manager.is_active(r.id):
            raise ApiError(409, "RUN_ACTIVE", "Run is still shutting down; retry shortly")
        reject_if_active(db, r.project_id, run_manager, "This run cannot resume", exclude=r.id)
        _require_orchestration()
        admit_run(db, dict(r.config))
        RunRepo(db).update(r, status="queued", cancel_requested=0, error=None, finished_at=None)
        ProjectRepo(db).touch(ProjectRepo(db).get(r.project_id), latest_run_id=r.id, status="queued")
        commit_or_conflict(db)
        emit(r.id, "log", "Run queued for resume from last checkpoint", stage=r.stage)
        run_manager.submit(r.id, resume=True)
    return run_out(r)
