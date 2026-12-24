from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy.orm import Session

from ...database.repositories import RecordRepo
from ...database.session import get_db
from ...schemas.assumption import Assumption
from ...schemas.claim import Claim, Graph
from ...schemas.experiment import Experiment
from ...schemas.report import Report
from ...schemas.test_result import TestResult
from ...security.path_validation import UnsafePathError, normalize_relative_path
from ...services import version_manager as vm
from ...services.artifact_manager import package_path
from ...services.report_generator import build_report, render_html
from ..deps import run_or_404
from ..errors import ApiError

router = APIRouter(tags=["scientific artifacts"])
TERMINAL = {"completed", "partial", "failed", "cancelled"}


@router.get("/runs/{run_id}/claims", response_model=list[Claim])
def claims(run_id: str, db: Session = Depends(get_db)):
    run_or_404(db, run_id)
    return [Claim(**c) for c in RecordRepo(db).list(run_id, "claim")]


@router.get("/runs/{run_id}/graph", response_model=Graph)
def graph(run_id: str, db: Session = Depends(get_db)):
    run_or_404(db, run_id)
    g = RecordRepo(db).get(run_id, "graph", "graph")
    return Graph(**g) if g else Graph(nodes=[], edges=[])


@router.get("/runs/{run_id}/files")
def files(run_id: str, db: Session = Depends(get_db)):
    run_or_404(db, run_id)
    return [{"path": p, "role": v.role, "version": v.version, "sha256": v.sha256, "size_bytes": len(v.content.encode()),
             "frozen": v.frozen, "author": v.author, "updated_at": v.created_at}
            for p, v in sorted(vm.latest_files(run_id).items())]


@router.get("/runs/{run_id}/file")
def file(run_id: str, path: str = Query(..., max_length=200), version: int | None = Query(None, ge=1),
         db: Session = Depends(get_db)):
    run_or_404(db, run_id)
    try:
        norm = normalize_relative_path(path)
    except UnsafePathError as e:
        raise ApiError(400, "INVALID_PATH", str(e))
    content = vm.get_content(run_id, norm, version)
    if content is None:
        raise ApiError(404, "FILE_NOT_FOUND", f"{norm} (version {version or 'latest'}) does not exist in this run")
    latest = vm.latest_files(run_id)[norm]
    return {"path": norm, "version": version or latest.version, "latest_version": latest.version, "content": content,
            "language": "python" if norm.endswith(".py") else "json" if norm.endswith(".json") else "text",
            "sha256": vm.sha(content)}


@router.get("/runs/{run_id}/versions")
def versions(run_id: str, db: Session = Depends(get_db)):
    run_or_404(db, run_id)
    return vm.all_versions(run_id)


@router.get("/runs/{run_id}/tests", response_model=list[TestResult])
def tests(run_id: str, db: Session = Depends(get_db)):
    run_or_404(db, run_id)
    return [TestResult(**t) for t in RecordRepo(db).list(run_id, "test")]


@router.get("/runs/{run_id}/experiments", response_model=list[Experiment])
def experiments(run_id: str, db: Session = Depends(get_db)):
    run_or_404(db, run_id)
    return [Experiment(**e) for e in RecordRepo(db).list(run_id, "experiment")]


@router.get("/runs/{run_id}/assumptions", response_model=list[Assumption])
def assumptions(run_id: str, db: Session = Depends(get_db)):
    run_or_404(db, run_id)
    return [Assumption(**a) for a in RecordRepo(db).list(run_id, "assumption")]


@router.get("/runs/{run_id}/report", response_model=Report, responses={200: {"content": {"text/html": {}}}})
def report(run_id: str, format: str = Query("json", pattern="^(json|html)$"), db: Session = Depends(get_db)):
    r = run_or_404(db, run_id)
    if r.status not in TERMINAL:
        raise ApiError(409, "REPORT_NOT_READY", f"Run is {r.status}; the report is available once it finishes")
    rep = build_report(run_id)
    if format == "html":
        return HTMLResponse(render_html(rep))
    return rep


@router.get("/runs/{run_id}/download")
def download(run_id: str, db: Session = Depends(get_db)):
    run_or_404(db, run_id)
    p = package_path(run_id)
    if not p.exists():
        raise ApiError(404, "PACKAGE_NOT_READY", "The reproduction package has not been built yet")
    return FileResponse(p, media_type="application/zip", filename=f"reproduction_{run_id}.zip")
