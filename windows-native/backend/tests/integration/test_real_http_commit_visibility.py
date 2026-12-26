"""Regression for a race only visible over real HTTP (TestClient hides it): a write acknowledged with 2xx must be
visible to the very next request. Starts the real app under Uvicorn on a free loopback port with temporary storage."""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import pytest

from ..conftest import PAPERS

ROOT = Path(__file__).resolve().parents[3]  # windows-native/
SERVE = ROOT / "verification" / "serve_temp.py"


@pytest.fixture(scope="module")
def live():
    if not SERVE.exists():
        pytest.skip("verification/serve_temp.py not present")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, RF_VERIFY_STORAGE=tempfile.mkdtemp(prefix="rf-http-"), RF_VERIFY_PORT=str(port))
    env.pop("GEMINI_API_KEY", None)
    proc = subprocess.Popen([sys.executable, "-I", "-S", "-B", str(SERVE)], env=env, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}/api/v1"
    try:
        # Keep the temporary PDFs and datasets on the loopback connection.
        with httpx.Client(base_url=base, transport=httpx.HTTPTransport(), timeout=30) as client:
            for _ in range(120):
                if proc.poll() is not None:
                    pytest.fail(f"temporary server exited with code {proc.returncode}")
                try:
                    if client.get("/health", timeout=2).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.5)
            else:
                pytest.fail("server did not start")
            yield client
    finally:
        proc.terminate()
        proc.wait(30)


def test_create_then_immediately_use_project_over_real_http(live):
    pdf = (PAPERS / "layernorm_heldout.pdf").read_bytes()
    for i in range(40):  # the original failure appeared in 2 of 5 live sequences
        pid = live.post("/projects", json={"name": f"race {i}"}).json()["id"]
        r = live.post(f"/projects/{pid}/paper", files={"file": ("p.pdf", pdf, "application/pdf")})
        assert r.status_code == 201, (i, r.text)
        assert live.get(f"/projects/{pid}").json()["paper_filename"] == "p.pdf", i
        ds = live.post(f"/projects/{pid}/dataset", files={"file": ("d.csv", b"a\n1\n", "text/csv")})
        assert ds.status_code == 201, (i, ds.text)
        assert live.get(f"/projects/{pid}/paper").json()["dataset_filename"] == "d.csv", i
