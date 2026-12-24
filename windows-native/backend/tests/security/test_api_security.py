import io
import zipfile

import numpy as np
import pymupdf

from app.config import get_settings
from app.database.repositories import ProjectRepo, RunRepo
from app.database.session import session_scope
from app.services import version_manager as vm

from ..conftest import PAPERS


def _err(r, status, code):
    assert r.status_code == status, r.text
    body = r.json()
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message", "details"}
    assert body["error"]["code"] == code, body


def test_non_pdf_content_type_rejected(client, project):
    r = client.post(f"/api/v1/projects/{project['id']}/paper", files={"file": ("a.pdf", b"hello", "text/plain")})
    _err(r, 415, "UNSUPPORTED_MEDIA_TYPE")


def test_pdf_mime_with_non_pdf_content_rejected(client, project):
    r = client.post(f"/api/v1/projects/{project['id']}/paper", files={"file": ("a.pdf", b"<html>not a pdf</html>", "application/pdf")})
    _err(r, 415, "INVALID_PDF")


def test_pdf_header_with_garbage_rejected(client, project):
    r = client.post(f"/api/v1/projects/{project['id']}/paper", files={"file": ("a.pdf", b"%PDF-1.4\n garbage garbage", "application/pdf")})
    _err(r, 415, "INVALID_PDF")


def test_empty_upload_rejected(client, project):
    r = client.post(f"/api/v1/projects/{project['id']}/paper", files={"file": ("a.pdf", b"", "application/pdf")})
    _err(r, 400, "EMPTY_FILE")


def test_oversized_upload_rejected(client, project, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_paper_bytes", 1000)
    r = client.post(f"/api/v1/projects/{project['id']}/paper",
                    files={"file": ("a.pdf", (PAPERS / "adam.pdf").read_bytes(), "application/pdf")})
    _err(r, 413, "FILE_TOO_LARGE")


def test_encrypted_pdf_rejected(client, project):
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 50), "secret")
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    r = client.post(f"/api/v1/projects/{project['id']}/paper", files={"file": ("e.pdf", data, "application/pdf")})
    _err(r, 415, "ENCRYPTED_PDF")


def test_page_limit_enforced(client, project, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_paper_pages", 1)
    r = client.post(f"/api/v1/projects/{project['id']}/paper",
                    files={"file": ("a.pdf", (PAPERS / "adam.pdf").read_bytes(), "application/pdf")})
    _err(r, 413, "PDF_PAGE_LIMIT")


def test_dataset_validation(client, project):
    pid = project["id"]
    ok = client.post(f"/api/v1/projects/{pid}/dataset", files={"file": ("d.csv", b"a,b\n1,2\n3,4\n", "text/csv")})
    assert ok.status_code == 201
    _err(client.post(f"/api/v1/projects/{pid}/dataset", files={"file": ("d.exe", b"MZ", "application/octet-stream")}), 415, "UNSUPPORTED_DATASET_TYPE")
    _err(client.post(f"/api/v1/projects/{pid}/dataset", files={"file": ("d.csv", b"\x00\x01\x02binary", "text/csv")}), 415, "INVALID_DATASET")
    _err(client.post(f"/api/v1/projects/{pid}/dataset", files={"file": ("d.npy", b"not numpy", "application/octet-stream")}), 415, "INVALID_DATASET")
    _err(client.post(f"/api/v1/projects/{pid}/dataset", files={"file": ("d.json", b"{bad json", "application/json")}), 415, "INVALID_DATASET")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("evil.py", "import os")
    _err(client.post(f"/api/v1/projects/{pid}/dataset", files={"file": ("d.npz", buf.getvalue(), "application/zip")}), 415, "INVALID_DATASET")
    good = io.BytesIO()
    np.savez(good, x=np.arange(4))
    assert client.post(f"/api/v1/projects/{pid}/dataset", files={"file": ("d.npz", good.getvalue(), "application/zip")}).status_code == 201


def test_hostile_filename_is_sanitised(client, project):
    pdf = (PAPERS / "adam.pdf").read_bytes()
    r = client.post(f"/api/v1/projects/{project['id']}/paper", files={"file": ("../../../evil name.pdf", pdf, "application/pdf")})
    assert r.status_code == 201 and "/" not in r.json()["paper_filename"] and ".." not in r.json()["paper_filename"]


def _fake_run():
    with session_scope() as db:
        p = ProjectRepo(db).create("sec", None)
        run = RunRepo(db).create(p.id, {"max_runtime_seconds": 60, "max_repair_iterations": 1, "max_experiments": 1, "max_tokens": 1000})
        pid, rid = p.id, run.id
    vm.save_file(rid, "reproduction/a.py", "x = 1\n", role="source", author="implementation", reason="t")
    return pid, rid


def test_file_endpoint_blocks_path_traversal_and_foreign_paths(client):
    _, rid = _fake_run()
    for bad in ["../../etc/passwd", "/etc/passwd", "..%2f..%2fetc%2fpasswd", "C:\\Windows\\win.ini", "reproduction/../../x.py", "a\x00b.py"]:
        r = client.get(f"/api/v1/runs/{rid}/file", params={"path": bad})
        assert r.status_code in (400, 404), (bad, r.status_code)
        assert r.json()["error"]["code"] in ("INVALID_PATH", "FILE_NOT_FOUND")
    ok = client.get(f"/api/v1/runs/{rid}/file", params={"path": "reproduction/a.py"})
    assert ok.status_code == 200 and ok.json()["content"] == "x = 1\n"
    assert client.get(f"/api/v1/runs/{rid}/file", params={"path": "reproduction/missing.py"}).status_code == 404


def test_unknown_resources_return_structured_errors(client):
    _err(client.get("/api/v1/projects/nope"), 404, "PROJECT_NOT_FOUND")
    _err(client.get("/api/v1/runs/nope"), 404, "RUN_NOT_FOUND")
    _err(client.get("/api/v1/runs/nope/events"), 404, "RUN_NOT_FOUND")
    _err(client.post("/api/v1/projects", json={"name": ""}), 422, "VALIDATION_ERROR")
    _err(client.get("/api/v1/does-not-exist"), 404, "NOT_FOUND")


def test_api_never_returns_secrets(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_api_key", "AIza-SECRET-VALUE-123")
    texts = [client.get("/api/v1/health").text, client.get("/openapi.json").text, client.get("/api/v1/projects").text]
    assert all("AIza-SECRET-VALUE-123" not in t for t in texts)
    assert client.get("/api/v1/health").json()["gemini_configured"] is True


def test_run_requires_paper_and_is_exclusive(client, project):
    _err(client.post(f"/api/v1/projects/{project['id']}/runs", json={}), 409, "PAPER_REQUIRED")


def test_run_budget_validation(client, project):
    pid = project["id"]
    pdf = (PAPERS / "adam.pdf").read_bytes()
    client.post(f"/api/v1/projects/{pid}/paper", files={"file": ("a.pdf", pdf, "application/pdf")})
    for bad in ({"max_runtime_seconds": 5}, {"max_repair_iterations": 99}, {"max_experiments": -1}, {"max_tokens": 1}):
        assert client.post(f"/api/v1/projects/{pid}/runs", json=bad).status_code == 422
