from __future__ import annotations

from sqlalchemy.orm import Session

from ..database.repositories import ProjectRepo, RunRepo
from ..models import Project, Run
from ..schemas.project import Project as ProjectOut
from ..schemas.run import Run as RunOut
from ..schemas.run import RunError
from .errors import ApiError


def project_or_404(db: Session, project_id: str) -> Project:
    p = ProjectRepo(db).get(project_id)
    if not p:
        raise ApiError(404, "PROJECT_NOT_FOUND", f"Project {project_id} does not exist")
    return p


def run_or_404(db: Session, run_id: str) -> Run:
    r = RunRepo(db).get(run_id)
    if not r:
        raise ApiError(404, "RUN_NOT_FOUND", f"Run {run_id} does not exist")
    return r


def project_out(p: Project) -> ProjectOut:
    return ProjectOut(id=p.id, name=p.name, objective=p.objective, created_at=p.created_at, updated_at=p.updated_at,
                      paper_filename=p.paper_filename, latest_run_id=p.latest_run_id, status=p.status)


def run_out(r: Run) -> RunOut:
    return RunOut(id=r.id, project_id=r.project_id, status=r.status, stage=r.stage, progress=round(r.progress or 0.0, 4),
                  config=r.config, usage=r.usage or {}, provider=r.provider,
                  error=RunError(**r.error) if r.error else None, summary=r.summary,
                  created_at=r.created_at, updated_at=r.updated_at, started_at=r.started_at, finished_at=r.finished_at)
