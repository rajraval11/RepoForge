import os
import shutil
import tempfile
import time
from pathlib import Path

import pytest

# Isolated storage + deterministic offline provider for the whole test session (set before app import).
_TMP = tempfile.mkdtemp(prefix="rf-tests-")
os.environ["STORAGE_DIR"] = _TMP
os.environ["DATABASE_URL"] = ""  # override any persistent database configured in .env
os.environ["LLM_PROVIDER"] = "offline"
os.environ["GEMINI_API_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.services.sandbox import DockerSandbox  # noqa: E402

PAPERS = Path(__file__).resolve().parent.parent / "benchmarks" / "papers"
TERMINAL = {"completed", "partial", "failed", "cancelled"}


def docker_ready() -> bool:
    return bool(DockerSandbox().check().get("available"))


requires_docker = pytest.mark.skipif(not docker_ready(), reason="Docker daemon / sandbox image not available")


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture()
def project(client):
    r = client.post("/api/v1/projects", json={"name": "t", "objective": None})
    assert r.status_code == 201
    return r.json()


def upload_paper(client, pid: str, name: str = "adam"):
    pdf = (PAPERS / f"{name}.pdf").read_bytes()
    r = client.post(f"/api/v1/projects/{pid}/paper", files={"file": (f"{name}.pdf", pdf, "application/pdf")})
    assert r.status_code == 201, r.text
    return r.json()


def wait_run(client, rid: str, timeout: float = 240, until=TERMINAL):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = client.get(f"/api/v1/runs/{rid}").json()
        if r["status"] in until:
            return r
        time.sleep(0.5)
    raise TimeoutError(f"run {rid} did not reach {until}: {r}")


def start_run(client, name: str = "adam", **budget):
    pid = client.post("/api/v1/projects", json={"name": name}).json()["id"]
    upload_paper(client, pid, name)
    r = client.post(f"/api/v1/projects/{pid}/runs", json=budget or {})
    assert r.status_code == 201, r.text
    return pid, r.json()["id"]
