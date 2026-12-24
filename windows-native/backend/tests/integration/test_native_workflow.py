"""Exercise routing and persistence without evaluating any generated Python on the host.

The scripted sandbox below emits synthetic JUnit/JSON fixtures for orchestration assertions.
Real execution and isolation have separate Docker-only suites.
"""
import io
import json
import threading
import time
import zipfile
from xml.etree import ElementTree as ET

import pytest

from app.agents.reference_kb import adam
from app.config import get_settings
from app.database.repositories import RecordRepo, RunRepo
from app.database.session import session_scope
from app.orchestration import checkpoints
from app.orchestration.graph import NODE_META, RunExecutor, run_manager
from app.schemas.run import RunCreate
from app.services.sandbox import DockerSandbox, SandboxResult, SandboxUnavailable
from ..conftest import start_run, upload_paper, wait_run


def cursor(rid):
    with session_scope() as db:
        return RecordRepo(db).get(rid, checkpoints.KIND, checkpoints.KEY)


def idle(rid):
    end = time.monotonic() + 15
    while run_manager.is_active(rid) and time.monotonic() < end:
        time.sleep(.02)
    assert not run_manager.is_active(rid)


@pytest.fixture
def job(client, project):
    upload_paper(client, project["id"])
    with session_scope() as db:
        return RunRepo(db).create(project["id"], RunCreate().model_dump()).id


class FixtureSandbox:
    def __init__(self, first_failure=False):
        self.calls = []
        self.first_failure = first_failure

    def environment_manifest(self):
        return {"image": "fixture", "packages": {}}

    def execute(self, files, mode, args, timeout):
        self.calls.append(mode)
        result = SandboxResult(mode, 0, "", "", False, False, .01)
        if mode == "pytest":
            root = ET.Element("testsuite")
            for name, *_ in adam.TEST_SPECS:
                row = ET.SubElement(root, "testcase", name=name)
                if self.first_failure and self.calls.count(mode) == 1 and name == "test_bias_correction_factors_explicit":
                    ET.SubElement(row, "failure", message="fixture assertion failure")
                    result.exit_code = 1
            result.files["junit.xml"] = ET.tostring(root)
        elif mode == "script":
            rows = [{"value": 1, "metrics": {"first_step_ratio": 1.0, "val_loss": 0.5}}]
            result.files[args["args"][1].split("/")[-1]] = json.dumps({"rows": rows}).encode()
        else:
            assert mode == "mutation"
        return result


def test_fixture_repair_loop_experiments_and_package(client, job, monkeypatch):
    monkeypatch.setattr(get_settings(), "offline_fault_injection", True)
    sandbox = FixtureSandbox(first_failure=True)
    assert RunExecutor(job, sandbox=sandbox).execute() == "completed"
    assert sandbox.calls == ["pytest", "pytest", "script", "script", "script", "mutation"]
    snap = cursor(job)
    assert snap["next_node"] is None
    assert snap["state"]["repair_iter"] == 1 and snap["state"]["experiments_done"] == 3
    url = "/api/v1/runs/" + job
    assert client.get(url).json()["usage"]["repair_iterations"] == 1
    assert client.get(url).json()["provider"] == "offline_reference"
    with zipfile.ZipFile(io.BytesIO(client.get(url + "/download").content)) as archive:
        assert archive.testzip() is None
        assert json.loads(archive.read("results/tests.json")) == client.get(url + "/tests").json()
    events = [json.loads(line[5:]) for line in client.get(url + "/events").text.splitlines() if line.startswith("data:")]
    assert events[-1]["type"] == "run_completed"
    assert {"test_completed", "experiment_completed", "stage_changed"} <= {e["type"] for e in events}


def test_cancel_and_resume_from_saved_step_without_repeating_generation(client, monkeypatch):
    arrived, release = threading.Event(), threading.Event()
    original = RunExecutor.n_generate_code
    generated = []
    sandbox = FixtureSandbox()

    def pause(self, state):
        result = original(self, state)
        generated.append(self.run_id)
        arrived.set()
        assert release.wait(20)
        return result

    monkeypatch.setattr(RunExecutor, "n_generate_code", pause)
    monkeypatch.setattr(DockerSandbox, "execute", sandbox.execute)
    monkeypatch.setattr(DockerSandbox, "environment_manifest", sandbox.environment_manifest)
    _, rid = start_run(client, "adam", max_experiments=1)
    url = "/api/v1/runs/" + rid
    try:
        assert arrived.wait(20)
        assert client.post(url + "/cancel").status_code == 200
    finally:
        release.set()
    idle(rid)
    assert client.get(url).json()["status"] == "cancelled"
    assert cursor(rid)["next_node"] == "run_tests" and not sandbox.calls
    assert client.post(url + "/resume").status_code == 200
    assert wait_run(client, rid, timeout=20)["status"] == "completed"
    idle(rid)
    assert generated == [rid] and sandbox.calls.count("script") == 1
    assert client.get(url).json()["usage"]["tokens"] == 0
    assert client.post(url + "/resume").status_code == 409
    assert cursor(rid)["next_node"] is None


def test_sandbox_failure_then_resume_with_new_executor(client, job, monkeypatch):
    def unavailable(*args, **kwargs):
        raise SandboxUnavailable("fixture unavailable")

    monkeypatch.setattr(DockerSandbox, "execute", unavailable)
    assert RunExecutor(job).execute() == "failed"
    assert cursor(job)["next_node"] == "run_tests"
    url = "/api/v1/runs/" + job
    prior = client.get(url).json()
    assert prior["error"]["code"] == "SANDBOX_UNAVAILABLE"
    with session_scope() as db:
        repo = RunRepo(db)
        repo.update(repo.get(job), status="running")
    assert run_manager.recover_orphans() >= 1
    assert client.get(url).json()["error"]["code"] == "INTERRUPTED"
    monkeypatch.setattr(RunExecutor, "n_generate_tests", lambda *a: pytest.fail("generation repeated"))
    assert RunExecutor(job, sandbox=FixtureSandbox()).execute(resume=True) == "completed"
    assert client.get(url).json()["usage"]["llm_calls"] == prior["usage"]["llm_calls"] + 1


def test_checkpoint_protects_provider_and_run_identity(job):
    with session_scope() as db:
        checkpoints.Cursor({"run_id": job}, "run_tests", "offline_reference", "model").save(db)
    with session_scope() as db:
        with pytest.raises(checkpoints.CheckpointError):
            checkpoints.Cursor.load(db, job, "gemini", "model", NODE_META)
        raw = cursor(job)
        raw["state"]["run_id"] = "different"
        RecordRepo(db).put(job, checkpoints.KIND, checkpoints.KEY, raw)
    assert RunExecutor(job, sandbox=FixtureSandbox()).execute(resume=True) == "failed"
    assert cursor(job)["state"]["run_id"] == "different"


def test_budget_already_spent_is_enforced_on_resume(client, job):
    executor = RunExecutor(job)
    with session_scope() as db:
        repo = RunRepo(db)
        repo.update(repo.get(job), usage={"tokens": 50000})
        checkpoints.Cursor({"run_id": job}, "run_tests", executor.llm.provider, executor.llm.model).save(db)
    sandbox = FixtureSandbox()
    assert RunExecutor(job, sandbox=sandbox).execute(resume=True) == "partial"
    assert not sandbox.calls
    assert "token budget" in client.get("/api/v1/runs/" + job).json()["error"]["message"]
