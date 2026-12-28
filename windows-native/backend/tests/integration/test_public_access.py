"""Exercise the deployed entry point with real SQLite and no provider or worker calls."""
import importlib.util
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database.session import session_scope
from app.orchestration.graph import run_manager
from app.services import public_access as access
from app.services.llm_client import BudgetExceeded, QuotaExhausted
from app.schemas.agent_io import ReviewDecision
from ..conftest import upload_paper
from ..unit.test_llm_checks import fake_client

ORIGIN = "https://reproforge-demo.vercel.app"


@pytest.fixture
def lab(client, monkeypatch, tmp_path):
    monkeypatch.setenv("RF_PUBLIC", "1")
    monkeypatch.setenv("RF_ORIGIN", ORIGIN)
    monkeypatch.setenv("RF_EXPIRES", str(int(time.time()) + 2200))
    monkeypatch.setenv("RF_SESSION_KEY", "s"*64)
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    monkeypatch.setattr(run_manager, "submit", lambda *a, **kw: None)
    monkeypatch.setattr(access, "_day", lambda: tmp_path.name)
    src = Path(__file__).resolve().parents[4] / "deploy/vercel/hosted.py"
    monkeypatch.chdir(tmp_path)
    Path("dist/assets").mkdir(parents=True)
    Path("dist/index.html").write_text("lab")
    spec = importlib.util.spec_from_file_location("rf_hosted", src)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    access.init()
    return module


def browser(lab, owner="a", network="b"):
    from secrets import token_hex
    c = TestClient(lab.app, base_url="https://sandbox.test", headers={"sec-fetch-site": "same-origin"})
    assert c.get("/api/v1/projects").status_code == 401
    body = f"{int(time.time())}.{token_hex(16)}.{owner*64}.{network*64}"
    ticket = {"ticket": body+"."+lab.sign("enter:"+body)}
    assert c.post("/_enter", data=ticket, follow_redirects=False).status_code == 403
    kwargs = dict(data=ticket, headers={"Origin": ORIGIN}, follow_redirects=False)
    assert c.post("/_enter", **kwargs).status_code == 303
    assert c.post("/_enter", **kwargs).status_code == 401
    assert c.get("/").text == "lab"
    return c


def new_project(c):
    response = c.post("/api/v1/projects", json={"name": "public"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_isolation_and_run_limits(lab):
    c = browser(lab)
    other = browser(lab, "c", "d")
    pid = new_project(c)
    url = "/api/v1/projects/" + pid
    assert c.post(url+"/runs").status_code == 409
    upload_paper(c, pid)
    run = c.post(url+"/runs", json=dict(max_tokens=2000000, max_runtime_seconds=3600, max_repair_iterations=10,
                                         max_experiments=20))
    assert run.status_code == 201, run.text
    assert run.json()["config"] == dict(max_tokens=50000, max_runtime_seconds=600, max_repair_iterations=3,
                                        max_experiments=3, objective=None)
    rid = "/api/v1/runs/" + run.json()["id"]
    assert not other.get("/api/v1/projects").json()
    for path in (url, url+"/paper", url+"/runs", rid, rid+"/report", rid+"/events", rid+"/download", rid+"/file"):
        assert other.get(path).status_code == 404
    assert other.delete(url).status_code == 404
    assert other.post(rid+"/cancel").status_code == 404
    assert c.post(rid+"/cancel").status_code == 200
    assert c.post(rid+"/resume").status_code == 200
    assert c.post(rid+"/cancel").status_code == 200
    assert c.post(rid+"/resume").status_code == 429
    assert c.delete(url).status_code == 204
    # Fresh cookie on the same network or a known browser on a different network cannot reset the quota.
    for second in (browser(lab,"e","b"),browser(lab,"a","d")):
        project = new_project(second)
        upload_paper(second, project)
        assert second.post("/api/v1/projects/"+project+"/runs").status_code == 429


def test_concurrent_requests_stop_at_cap(lab):
    def debit(n):
        try:
            access.reserve(f"test-concurrency-{n}", 50000)
            return True
        except BudgetExceeded:
            return False
    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sum(pool.map(debit, range(12))) == 3


def test_quota_signal_pauses_other_runs(lab, monkeypatch):
    calls = []
    def generate(**kwargs):
        calls.append(1)
        raise Exception("429 RESOURCE_EXHAUSTED")
    c = fake_client(monkeypatch, generate)
    c.public_run_id = "test-first"
    with pytest.raises(QuotaExhausted):
        c.structured("review_test", ReviewDecision, "sys", "fixture")
    c.public_run_id = "test-second"
    with pytest.raises(BudgetExceeded):
        c.structured("review_test", ReviewDecision, "sys", "fixture")
    assert len(calls) == 1


def test_retries_cannot_reset_call_count(lab):
    for n in range(12):
        access.settle(access.reserve("test-cap", 8000), 20)
    with pytest.raises(BudgetExceeded):
        access.reserve("test-cap", 8000)
    assert access.reserve("test-different", 149760)
    with pytest.raises(BudgetExceeded):
        access.reserve("test-third", 1)


def test_shared_start_limit(lab):
    for n in range(10):
        access.visitor.set((f"user{n}", f"network{n}"))
        with session_scope() as db:
            access.limit(db, "starts or resumes", 2, 10)
    access.visitor.set(("new-user", "new-network"))
    with pytest.raises(lab.ApiError) as err, session_scope() as db:
        access.limit(db, "starts or resumes", 2, 10)
    assert err.value.status == 429
