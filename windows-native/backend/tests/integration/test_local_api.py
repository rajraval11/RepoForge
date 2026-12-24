"""HTTP and persistence checks that need no generated-code execution."""
import io
import json
import zipfile

import pytest

from app.database.repositories import RunRepo
from app.database.session import session_scope
from app.orchestration.budgets import RunCancelled, guard
from app.orchestration.graph import RunExecutor, run_manager
from app.schemas.run import RunCreate
from app.services.event_manager import emit
from app.services.version_manager import save_file
from scripts.replay_package import read_inputs
from ..conftest import upload_paper


def test_base_urls_open_api_docs(client):
    for path in ("/", "/api/v1", "/api/v1/"):
        response = client.get(path)
        assert response.status_code == 200 and response.url.path == "/docs"
        assert "swagger-ui" in response.text
    paths = client.get("/openapi.json").json()["paths"]
    assert "/" not in paths and "/api/v1" not in paths


@pytest.fixture
def queued(project):
    with session_scope() as db:
        return RunRepo(db).create(project["id"], RunCreate().model_dump()).id


def test_unavailable_graph_never_queues_or_mutates(client, project, monkeypatch):
    monkeypatch.setattr(run_manager, "available", lambda: False)
    assert client.get("/api/v1/health").json()["orchestration_available"] is False
    upload_paper(client, project["id"])
    url = "/api/v1/projects/" + project["id"] + "/runs"
    assert client.post(url, json={}).status_code == 503
    assert client.get(url).json() == []


def test_sse_cancel_and_resume_dispatch(client, queued, monkeypatch):
    url = "/api/v1/runs/" + queued
    first = emit(queued, "log", "queued")
    assert client.post(url + "/cancel").json()["status"] == "cancelled"
    assert client.post(url + "/cancel").status_code == 409
    for options in ({"headers": {"Last-Event-ID": first["id"]}}, {"params": {"after": first["id"]}}):
        stream = client.get(url + "/events", **options)
        assert stream.headers["content-type"].startswith("text/event-stream")
        events = [json.loads(l[5:]) for l in stream.text.splitlines() if l.startswith("data:")]
        assert [e["type"] for e in events] == ["run_cancelled"]
    monkeypatch.setattr(run_manager, "available", lambda: False)
    assert client.post(url + "/resume").status_code == 503
    assert client.get(url).json()["status"] == "cancelled"
    submitted = []
    monkeypatch.setattr(run_manager, "available", lambda: True)
    monkeypatch.setattr(run_manager, "submit", lambda rid, resume: submitted.append((rid, resume)))
    assert client.post(url + "/resume").json()["status"] == "queued"
    assert submitted == [(queued, True)]
    assert client.post(url + "/resume").status_code == 409


def test_active_cancel_visible_at_next_guard(client, queued, monkeypatch):
    monkeypatch.setattr(run_manager, "is_active", lambda rid: True)
    assert client.post(f"/api/v1/runs/{queued}/cancel").status_code == 200
    with pytest.raises(RunCancelled):
        guard(queued, RunExecutor(queued).budget)


def test_module_skip_survives_worker_restart_and_failed_amendment(client, queued, monkeypatch):
    job = RunExecutor(queued)
    state = {"module_skips": [["tests/test_focal.py", "no torch"]], "tests_green": False}
    decision = job.n_evaluate_tests(state)
    assert decision["diagnosis"]["recommendation"] == "amend_tests"
    monkeypatch.setattr(job.ver_agent, "fix_tests", lambda *args: ({}, "no correction"))
    assert job.n_amend_tests(decision)["blocked_by_environment"] is True


def test_partial_report_zip_and_replay_inputs(client, queued, tmp_path):
    job = RunExecutor(queued)
    save_file(queued, "tests/test_example.py", "# fixture only", role="test", author="verification", reason="fixture")
    job.n_report({"terminate_reason": "fixture"})
    url = f"/api/v1/runs/{queued}"
    response = client.get(url + "/download")
    assert response.status_code == 200 and "attachment" in response.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        assert z.testzip() is None
        assert json.loads(z.read("report/report.json"))["run_status"] == "partial"
        assert json.loads(z.read("results/tests.json")) == client.get(url + "/tests").json()
        assert b"scripts.replay_package" in z.read("REPRODUCE.md")
    tmp = tmp_path / "package.zip"
    tmp.write_bytes(response.content)
    assert read_inputs(tmp, 512) == {"tests/test_example.py": b"# fixture only"}
    with pytest.raises(ValueError):
        read_inputs(tmp, 1)
    with zipfile.ZipFile(tmp, "w") as z:
        z.writestr("tests/../bad.py", "fixture")
    with pytest.raises(ValueError):
        read_inputs(tmp, 512)
