from __future__ import annotations

import hashlib
import os
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ...database.repositories import ProjectRepo, RecordRepo
from ...database.session import get_db
from ...schemas.project import Project
from ...security.upload_validation import UploadError, validate_dataset, validate_paper
from ...services.pdf_parser import parse_pdf
from ...utils.storage import dataset_dir, paper_path
from ...orchestration.graph import run_manager
from ..deps import project_or_404, project_out
from ..errors import ApiError
from ..project_lock import project_lock, reject_if_active

router = APIRouter(tags=["research inputs"])


@router.post("/projects/{project_id}/paper", response_model=Project, status_code=201)
async def upload_paper(project_id: str, file: UploadFile = File(..., description="PDF (multipart field 'file')"),
                       db: Session = Depends(get_db)):
    p = project_or_404(db, project_id)
    reject_if_active(db, p.id, run_manager, "The paper cannot be replaced")  # fast path before reading the body
    try:
        data, name, pages = await validate_paper(file)
    except UploadError as e:
        raise ApiError(e.status, e.code, e.message, e.details)
    with project_lock(project_id):
        reject_if_active(db, p.id, run_manager, "The paper cannot be replaced")  # authoritative check under the lock
        _atomic_write(paper_path(project_id), data)
        ProjectRepo(db).touch(p, paper_filename=name, paper_pages=pages, paper_sha256=hashlib.sha256(data).hexdigest(),
                              status="paper_uploaded")
        db.commit()
    return project_out(p)


def _atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)  # readers see the old or the new file, never a partial one


@router.post("/projects/{project_id}/dataset", response_model=Project, status_code=201)
async def upload_dataset(project_id: str, file: UploadFile = File(..., description="csv/json/npy/npz (multipart field 'file')"),
                         db: Session = Depends(get_db)):
    p = project_or_404(db, project_id)
    reject_if_active(db, p.id, run_manager, "The dataset cannot be replaced")
    try:
        data, name = await validate_dataset(file)
    except UploadError as e:
        raise ApiError(e.status, e.code, e.message, e.details)
    with project_lock(project_id):
        reject_if_active(db, p.id, run_manager, "The dataset cannot be replaced")
        d = dataset_dir(project_id)
        staged = d.parent / f".dataset-{uuid.uuid4().hex}"
        staged.mkdir()
        (staged / name).write_bytes(data)
        old = d.parent / f".dataset-old-{uuid.uuid4().hex}"
        os.replace(d, old)       # the previous dataset survives until the new one is in place
        os.replace(staged, d)
        shutil.rmtree(old, ignore_errors=True)
        ProjectRepo(db).touch(p, dataset_filename=name)
        db.commit()
    return project_out(p)


@router.get("/projects/{project_id}/paper", summary="Paper metadata + page text (JSON) or the PDF (?format=pdf)")
def get_paper(project_id: str, request: Request, format: str | None = None, db: Session = Depends(get_db)):
    p = project_or_404(db, project_id)
    if not p.paper_filename or not paper_path(project_id).exists():
        raise ApiError(404, "PAPER_NOT_UPLOADED", "No paper has been uploaded for this project")
    if format == "pdf" or "application/pdf" in request.headers.get("accept", ""):
        return FileResponse(paper_path(project_id), media_type="application/pdf", filename=p.paper_filename)
    parsed = parse_pdf(paper_path(project_id).read_bytes())
    return {"project_id": p.id, "filename": p.paper_filename, "page_count": parsed.page_count, "sha256": parsed.sha256,
            "title": parsed.title, "dataset_filename": p.dataset_filename,
            "pages": [{"page": pg.number, "text": pg.text, "tables": pg.tables} for pg in parsed.pages],
            "warnings": parsed.injection_warnings, "pdf_url": f"/api/v1/projects/{p.id}/paper?format=pdf"}


@router.get("/projects/{project_id}/extraction", summary="Structured extraction of the project's latest run")
def get_extraction(project_id: str, db: Session = Depends(get_db)):
    p = project_or_404(db, project_id)
    if not p.latest_run_id:
        raise ApiError(404, "EXTRACTION_NOT_AVAILABLE", "No run has been started for this project yet")
    rr = RecordRepo(db)
    ext = rr.get(p.latest_run_id, "extraction", "extraction")
    if not ext:
        raise ApiError(404, "EXTRACTION_NOT_AVAILABLE", "Extraction has not completed for the latest run")
    ext = dict(ext)
    ext["claims"] = rr.list(p.latest_run_id, "claim") or ext["claims"]
    return {"project_id": p.id, "run_id": p.latest_run_id, **ext}
