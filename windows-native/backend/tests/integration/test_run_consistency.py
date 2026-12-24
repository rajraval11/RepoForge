"""Run consistency: blank names, input replacement during execution, resume conflicts and concurrent creation races.

Worker submission is replaced by a no-op so runs stay 'queued'; this makes the races deterministic and executes no
research code. Real worker behaviour is covered by the Docker-backed pipeline tests.
"""
import threading

import pytest
from sqlalchemy.exc import IntegrityError

from app.api.errors import ApiError
from app.api.v1 import runs as runs_api
from app.database.repositories import ProjectRepo, RunRepo
from app.database.session import session_scope
from app.orchestration.graph import run_manager

from ..conftest import PAPERS, upload_paper

CFG = {"max_runtime_seconds": 60, "max_repair_iterations": 0, "max_experiments": 0, "max_tokens": 1000, "objective": None}


@pytest.fixture()
def no_worker(monkeypatch):
    submitted = []
    monkeypatch.setattr(run_manager, "submit", lambda rid, **kw: submitted.append((rid, kw)))
    return submitted


@pytest.fixture()
def ready_project(client):
    pid = client.post("/api/v1/projects", json={"name": "consistency"}).json()["id"]
    upload_paper(client, pid, "layernorm_heldout")
    return pid


def _cancel(client, rid):
    r = client.post(f"/api/v1/runs/{rid}/cancel")
    assert r.status_code == 200 and client.get(f"/api/v1/runs/{rid}").json()["status"] == "cancelled"


# ---- names ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["", " ", "   ", "\t\n", "\u3000"])
def test_blank_or_whitespace_project_names_rejected(client, name):
    r = client.post("/api/v1/projects", json={"name": name})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_project_name_is_trimmed_and_blank_objective_becomes_null(client):
    r = client.post("/api/v1/projects", json={"name": "  Adam demo  ", "objective": "   "})
    assert r.status_code == 201 and r.json()["name"] == "Adam demo" and r.json()["objective"] is None


# ---- concurrent run creation --------------------------------------------------------------------------------------
def test_concurrent_run_creation_yields_exactly_one_run(client, ready_project, no_worker):
    n = 8
    barrier, results = threading.Barrier(n), []

    def worker():
        from app.database.session import get_db
        gen = get_db()
        db = next(gen)
        barrier.wait()
        try:
            run = runs_api.create_run(ready_project, None, db)
            results.append(("ok", run.id))
        except ApiError as e:
            results.append((e.code, None))
        finally:
            gen.close()

    threads = [threading.Thread(target=worker) for _ in range(n)]
    [t.start() for t in threads]
    [t.join(30) for t in threads]
    ok = [r for r in results if r[0] == "ok"]
    assert len(results) == n and len(ok) == 1, results
    assert all(code == "RUN_ACTIVE" for code, _ in results if code != "ok"), results
    with session_scope() as db:
        active = [r for r in RunRepo(db).for_project(ready_project) if r.status in ("queued", "running")]
    assert [r.id for r in active] == [ok[0][1]] and len(no_worker) == 1
    _cancel(client, ok[0][1])


def test_database_rejects_a_second_active_run_even_without_the_api_lock(client, ready_project):
    with session_scope() as db:
        RunRepo(db).create(ready_project, CFG)
    with pytest.raises(IntegrityError):
        with session_scope() as db:  # a different process / code path that skips the lock
            RunRepo(db).create(ready_project, CFG)
    with session_scope() as db:
        for r in RunRepo(db).for_project(ready_project):
            RunRepo(db).update(r, status="cancelled")
    with session_scope() as db:  # terminal runs never block a new one
        RunRepo(db).create(ready_project, CFG)


def test_http_create_while_active_returns_structured_409(client, ready_project, no_worker):
    first = client.post(f"/api/v1/projects/{ready_project}/runs", json={})
    assert first.status_code == 201
    second = client.post(f"/api/v1/projects/{ready_project}/runs", json={})
    assert second.status_code == 409
    err = second.json()["error"]
    assert err["code"] == "RUN_ACTIVE" and err["details"]["active_run_id"] == first.json()["id"]
    _cancel(client, first.json()["id"])


# ---- resume conflicts ------------------------------------------------------------------------------------------------
def test_resume_is_rejected_while_another_run_of_the_project_is_active(client, ready_project, no_worker):
    a = client.post(f"/api/v1/projects/{ready_project}/runs", json={}).json()["id"]
    _cancel(client, a)
    b = client.post(f"/api/v1/projects/{ready_project}/runs", json={}).json()["id"]
    r = client.post(f"/api/v1/runs/{a}/resume")
    assert r.status_code == 409 and r.json()["error"]["code"] == "RUN_ACTIVE"
    assert r.json()["error"]["details"]["active_run_id"] == b
    assert client.get(f"/api/v1/runs/{a}").json()["status"] == "cancelled"  # untouched
    _cancel(client, b)
    assert client.post(f"/api/v1/runs/{a}/resume").status_code == 200  # allowed once nothing else is active
    _cancel(client, a)


def test_concurrent_resume_of_the_same_run_resumes_it_once(client, ready_project, no_worker):
    rid = client.post(f"/api/v1/projects/{ready_project}/runs", json={}).json()["id"]
    _cancel(client, rid)
    no_worker.clear()
    n = 6
    barrier, results = threading.Barrier(n), []

    def worker():
        from app.database.session import get_db
        gen = get_db()
        db = next(gen)
        barrier.wait()
        try:
            runs_api.resume_run(rid, db)
            results.append("ok")
        except ApiError as e:
            results.append(e.code)
        finally:
            gen.close()

    threads = [threading.Thread(target=worker) for _ in range(n)]
    [t.start() for t in threads]
    [t.join(30) for t in threads]
    assert results.count("ok") == 1 and len(no_worker) == 1, results
    assert set(results) - {"ok"} <= {"RUN_NOT_RESUMABLE", "RUN_ACTIVE"}
    _cancel(client, rid)


# ---- research inputs are frozen while a run is active -------------------------------------------------------------------
def test_inputs_cannot_be_replaced_during_an_active_run(client, ready_project, no_worker):
    from app.utils.storage import paper_path
    before = paper_path(ready_project).read_bytes()
    rid = client.post(f"/api/v1/projects/{ready_project}/runs", json={}).json()["id"]
    pdf = (PAPERS / "adam.pdf").read_bytes()
    r = client.post(f"/api/v1/projects/{ready_project}/paper", files={"file": ("adam.pdf", pdf, "application/pdf")})
    assert r.status_code == 409 and r.json()["error"]["code"] == "RUN_ACTIVE"
    r = client.post(f"/api/v1/projects/{ready_project}/dataset", files={"file": ("d.csv", b"a,b\n1,2\n", "text/csv")})
    assert r.status_code == 409 and r.json()["error"]["code"] == "RUN_ACTIVE"
    assert paper_path(ready_project).read_bytes() == before  # the running job keeps its original input
    assert client.get(f"/api/v1/projects/{ready_project}").json()["paper_filename"] == "layernorm_heldout.pdf"
    assert client.delete(f"/api/v1/projects/{ready_project}").status_code == 409
    _cancel(client, rid)
    assert client.post(f"/api/v1/projects/{ready_project}/paper", files={"file": ("adam.pdf", pdf, "application/pdf")}).status_code == 201
    assert paper_path(ready_project).read_bytes() == pdf


def test_dataset_replacement_is_atomic_and_leaves_one_file(client, ready_project):
    from app.utils.storage import dataset_dir
    for name, body in (("first.csv", b"a\n1\n"), ("second.csv", b"b\n2\n")):
        assert client.post(f"/api/v1/projects/{ready_project}/dataset", files={"file": (name, body, "text/csv")}).status_code == 201
    d = dataset_dir(ready_project)
    assert [f.name for f in d.iterdir()] == ["second.csv"] and (d / "second.csv").read_bytes() == b"b\n2\n"
    assert not [x for x in d.parent.iterdir() if x.name.startswith(".dataset")]  # no staging leftovers


def test_failed_upload_keeps_the_previous_dataset(client, ready_project):
    from app.utils.storage import dataset_dir
    assert client.post(f"/api/v1/projects/{ready_project}/dataset", files={"file": ("ok.csv", b"a\n1\n", "text/csv")}).status_code == 201
    bad = client.post(f"/api/v1/projects/{ready_project}/dataset", files={"file": ("bad.npy", b"\x93NUMPY", "application/octet-stream")})
    assert bad.status_code == 415
    assert [f.name for f in dataset_dir(ready_project).iterdir()] == ["ok.csv"]
