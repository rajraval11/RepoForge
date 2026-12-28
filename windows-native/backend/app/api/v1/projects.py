from __future__ import annotations

import shutil

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from ...database.repositories import ProjectRepo, RunRepo
from ...database.session import get_db
from ...orchestration.graph import run_manager
from ...schemas.project import Project, ProjectCreate
from ...services import version_manager as vm
from ...services import public_access
from ...utils.storage import project_dir
from ..deps import project_or_404, project_out
from ..errors import ApiError
from ..project_lock import project_lock

router = APIRouter(tags=["projects"])


@router.get("/projects", response_model=list[Project])
def list_projects(db: Session = Depends(get_db)):
    return [project_out(p) for p in public_access.visible_projects(db, ProjectRepo(db).list())]


@router.post("/projects", response_model=Project, status_code=201)
def create_project(body: ProjectCreate, db: Session = Depends(get_db)):
    if public_access.enabled():
        public_access.limit(db, "new projects", 6, 60)
    p = ProjectRepo(db).create(body.name.strip(), body.objective)
    public_access.own_project(db, p.id)
    # Commit BEFORE responding. The get_db teardown commit can run after the response is sent, so a fast client's next
    # request (e.g. the paper upload) could otherwise get PROJECT_NOT_FOUND. Found by live HTTP verification.
    db.commit()
    return project_out(p)


@router.get("/projects/{project_id}", response_model=Project)
def get_project(project_id: str, db: Session = Depends(get_db)):
    return project_out(project_or_404(db, project_id))


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: str, db: Session = Depends(get_db)):
    p = project_or_404(db, project_id)
    with project_lock(project_id):
        runs = RunRepo(db).for_project(p.id)
        if any(run_manager.is_active(r.id) or r.status in ("queued", "running") for r in runs):
            raise ApiError(409, "RUN_ACTIVE", "Cancel the active run before deleting the project")
        run_ids = [r.id for r in runs]
        ProjectRepo(db).delete(p)
        db.commit()
    shutil.rmtree(project_dir(project_id), ignore_errors=True)
    for rid in run_ids:
        shutil.rmtree(vm.run_dir(rid), ignore_errors=True)
    return Response(status_code=204)
