"""End-to-end runs through the real API, native orchestrator and Docker sandbox (offline reference provider)."""
import io
import json
import zipfile

import pytest

from app.config import get_settings
from app.database.repositories import RunRepo
from app.database.session import session_scope

from ..conftest import requires_docker, start_run, wait_run



@pytest.fixture()
def fault(monkeypatch):
    monkeypatch.setattr(get_settings(), "offline_fault_injection", True)


def _json(client, rid, what):
    r = client.get(f"/api/v1/runs/{rid}/{what}")
    assert r.status_code == 200, r.text
    return r.json()


@requires_docker
def test_full_pipeline_with_fault_injection_repairs_and_verifies(client, fault):
    pid, rid = start_run(client, "adam")
    run = wait_run(client, rid)
    assert run["status"] == "completed", run
    assert run["usage"]["repair_iterations"] == 1 and run["usage"]["fault_injection"] is True
    assert run["provider"] == "offline_reference"
    tests = _json(client, rid, "tests")
    assert len(tests) == 15 and all(t["status"] in ("passed", "skipped") for t in tests)
    assert {t["status"] for t in tests} == {"passed", "skipped"}  # torch differential test is skipped, not faked
    # the repair is visible in version history; the frozen tests never changed
    versions = _json(client, rid, "versions")
    src = [v for v in versions if v["path"] == "reproduction/adam.py"]
    assert [v["version"] for v in src] == [1, 2] and all(v["author"] == "implementation" for v in src)
    assert all(v["version"] == 1 and v["frozen"] for v in versions if v["role"] == "test")
    v1 = client.get(f"/api/v1/runs/{rid}/file", params={"path": "reproduction/adam.py", "version": 1}).json()["content"]
    v2 = client.get(f"/api/v1/runs/{rid}/file", params={"path": "reproduction/adam.py"}).json()["content"]
    assert v1 != v2 and "m_hat = m_new\n" in v1 and "1.0 - beta1 ** t" in v2
    # claims: every claim has source evidence and a verdict derived from executed evidence
    claims = _json(client, rid, "claims")
    assert claims and all(c["source_page"] >= 1 and c["source_excerpt"] for c in claims)
    assert all(c["verdict"] in ("supported", "partially_supported", "contradicted_under_tested_conditions", "inconclusive", "not_tested") for c in claims)
    assert all(c["test_ids"] or c["experiment_ids"] or c["verdict"] == "not_tested" for c in claims)
    ids = {t["id"] for t in tests}
    assert all(set(c["test_ids"]) <= ids for c in claims)
    # experiments: controlled, machine-collected, honest about comparability
    exps = {e["id"]: e for e in _json(client, rid, "experiments")}
    assert exps["exp-adam-first-step"]["comparison_valid"] is True and exps["exp-adam-first-step"]["metrics"]["relative_error_vs_reported"] < 0.05
    assert exps["exp-adam-lr"]["comparison_valid"] is False and exps["exp-adam-lr"]["metrics"]["n_runs"] == 12
    skipped = [e for e in exps.values() if e["status"] == "skipped"]
    assert skipped and all(e["metrics"] is None and e["comparison_valid"] is False for e in skipped)  # MNIST result not faked
    # assumptions and graph
    asm = {a["id"]: a for a in _json(client, rid, "assumptions")}
    assert asm["asm-adam-lr"]["status"] == "investigated" and asm["asm-adam-lr"]["experiment_ids"] == ["exp-adam-lr"]
    g = _json(client, rid, "graph")
    types = {n["type"] for n in g["nodes"]}
    assert {"claim", "equation", "file", "test", "experiment", "verdict", "assumption", "source"} <= types
    node_ids = {n["id"] for n in g["nodes"]}
    assert all(e["source"] in node_ids and e["target"] in node_ids for e in g["edges"])
    # report + package
    rep = _json(client, rid, "report")
    assert rep["scope"] == "component_level" and rep["summary"]["repair_iterations_used"] == 1
    assert any("OFFLINE REFERENCE" in l for l in rep["limitations"]) and any("fault injection" in l.lower() for l in rep["limitations"])
    assert [t["failed"] for t in rep["test_runs"]] == [rep["test_runs"][0]["failed"], 0] and rep["test_runs"][0]["failed"] > 0
    assert rep["diagnoses"][0]["category"] == "incorrect_implementation"
    html = client.get(f"/api/v1/runs/{rid}/report", params={"format": "html"})
    assert html.status_code == 200 and "Reproduction Passport" in html.text
    z = client.get(f"/api/v1/runs/{rid}/download")
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    for need in ("reproduction/adam.py", "tests/test_adam_math.py", "experiments/exp_adam.py", "results/claims.json", "results/experiments.json",
                 "results/assumptions.json", "logs/execution.log", "report/report.html", "REPRODUCE.md", "results/frozen_tests.json",
                 "environment/requirements.lock.txt", "results/source_references.json"):
        assert need in names, need
    lock = zipfile.ZipFile(io.BytesIO(z.content)).read("environment/requirements.lock.txt").decode()
    assert "numpy==1.26.4" in lock
    # mutation analysis ran against the frozen suite
    assert rep["mutation"] and rep["mutation"]["mutants"] and 0.0 <= rep["mutation"]["mutation_score"] <= 1.0
    proj = client.get(f"/api/v1/projects/{pid}").json()
    assert proj["latest_run_id"] == rid and proj["status"] == "completed"
    ext = client.get(f"/api/v1/projects/{pid}/extraction").json()
    assert ext["run_id"] == rid and ext["claims"] and ext["equations"]


@requires_docker
def test_numerical_instability_is_diagnosed_distinctly(client, fault):
    _, rid = start_run(client, "attention")
    run = wait_run(client, rid)
    assert run["status"] == "completed"
    diag = _json(client, rid, "report")["diagnoses"]
    assert diag[0]["category"] == "numerical_instability" and "test_numerical_stability_large_scores_stay_finite" in diag[0]["affected_tests"]


@requires_docker
def test_clean_run_needs_no_repair_and_is_reproducible(client):
    results = []
    for _ in range(2):
        _, rid = start_run(client, "focal_loss")
        run = wait_run(client, rid)
        assert run["status"] == "completed" and run["usage"]["repair_iterations"] == 0
        tests = {t["id"]: t["status"] for t in _json(client, rid, "tests")}
        exps = {e["id"]: (e["metrics"] or {}).get("overall_mean") for e in _json(client, rid, "experiments")}
        results.append((tests, exps))
    assert results[0][0] == results[1][0]
    assert results[0][1] == results[1][1], "experiments must be bit-for-bit reproducible with fixed seeds"
    assert all(v == "passed" for v in results[0][0].values())


def test_unsupported_paper_ends_partial_with_reason_and_no_fabrication(client):
    _, rid = start_run(client, "layernorm_heldout")
    run = wait_run(client, rid)
    assert run["status"] == "partial" and "unsupported" in run["error"]["message"]
    assert _json(client, rid, "claims") == [] and _json(client, rid, "tests") == [] and _json(client, rid, "files") == []
    assert client.get(f"/api/v1/runs/{rid}/download").status_code == 200  # a (partial) package still exists
    rep = _json(client, rid, "report")
    assert rep["run_status"] == "partial" and any("partial" in l or "incomplete" in l for l in rep["limitations"])


@requires_docker
def test_repair_budget_zero_ends_partial_and_keeps_failure_evidence(client, fault):
    _, rid = start_run(client, "adam", max_repair_iterations=0)
    run = wait_run(client, rid)
    assert run["status"] == "partial" and "repair budget" in run["error"]["message"]
    assert run["usage"]["repair_iterations"] == 0
    tests = _json(client, rid, "tests")
    assert any(t["status"] == "failed" for t in tests)
    assert _json(client, rid, "experiments") == []  # experiments are not run on an unverified implementation
    verdicts = {c["verdict"] for c in _json(client, rid, "claims")}
    assert "contradicted_under_tested_conditions" in verdicts or "partially_supported" in verdicts


@requires_docker
def test_experiment_budget_is_enforced_and_unrun_designs_are_recorded(client):
    _, rid = start_run(client, "adam", max_experiments=1)
    run = wait_run(client, rid)
    assert run["status"] == "completed" and run["usage"]["experiments_run"] == 1
    exps = _json(client, rid, "experiments")
    assert sum(e["status"] == "completed" for e in exps) == 1
    not_run = [e for e in exps if e["status"] == "skipped" and "budget" in (e["conclusion"] or "")]
    assert len(not_run) == 2 and all(e["metrics"] is None for e in not_run)
    asm = {a["id"]: a for a in _json(client, rid, "assumptions")}
    assert any(a["status"] == "not_investigated" and "budget" in a["uncertainty"] for a in asm.values())


def test_runtime_budget_exhaustion_produces_partial_report(client):
    from app.orchestration.graph import RunExecutor
    from app.database.repositories import ProjectRepo
    from ..conftest import upload_paper
    pid = client.post("/api/v1/projects", json={"name": "rt"}).json()["id"]
    upload_paper(client, pid, "adam")
    with session_scope() as db:
        run = RunRepo(db).create(pid, {"max_runtime_seconds": 1, "max_repair_iterations": 1, "max_experiments": 1, "max_tokens": 5000, "objective": None})
        rid = run.id
    status = RunExecutor(rid).execute()
    assert status == "partial"
    r = client.get(f"/api/v1/runs/{rid}").json()
    assert "runtime budget" in r["error"]["message"]


def test_token_budget_exhaustion_produces_partial_report(client):
    from app.orchestration.graph import RunExecutor
    from ..conftest import upload_paper
    pid = client.post("/api/v1/projects", json={"name": "tok"}).json()["id"]
    upload_paper(client, pid, "adam")
    with session_scope() as db:
        run = RunRepo(db).create(pid, {"max_runtime_seconds": 300, "max_repair_iterations": 1, "max_experiments": 1, "max_tokens": 1000, "objective": None})
        run.usage = {**run.usage, "tokens": 1000}
        rid = run.id
    assert RunExecutor(rid).execute() == "partial"
    assert "token budget" in client.get(f"/api/v1/runs/{rid}").json()["error"]["message"]


@requires_docker
def test_cancel_then_resume_from_checkpoint(client, fault):
    import time
    pid, rid = start_run(client, "adam")
    t0 = time.time()
    while client.get(f"/api/v1/runs/{rid}").json()["stage"] in (None, "extracting") and time.time() - t0 < 60:
        time.sleep(0.2)
    c = client.post(f"/api/v1/runs/{rid}/cancel")
    assert c.status_code == 200
    run = wait_run(client, rid)
    assert run["status"] == "cancelled"
    types = [json.loads(l[5:])["type"] for l in client.get(f"/api/v1/runs/{rid}/events").text.splitlines() if l.startswith("data:")]
    assert "run_cancelled" in types
    assert client.post(f"/api/v1/runs/{rid}/cancel").status_code == 409  # already finished
    r = client.post(f"/api/v1/runs/{rid}/resume")
    assert r.status_code == 200
    run = wait_run(client, rid)
    assert run["status"] == "completed"
    # no duplicated side effects: still exactly one repair and a single frozen version of each test file
    versions = _json(client, rid, "versions")
    assert [v["version"] for v in versions if v["path"] == "reproduction/adam.py"] == [1, 2]
    assert client.post(f"/api/v1/runs/{rid}/resume").status_code == 409  # completed runs are not resumable


@requires_docker
def test_sse_stream_is_replayable_and_resumable(client):
    _, rid = start_run(client, "attention")
    wait_run(client, rid)
    r = client.get(f"/api/v1/runs/{rid}/events")
    assert r.headers["content-type"].startswith("text/event-stream")
    evs = [json.loads(l[5:]) for l in r.text.splitlines() if l.startswith("data:")]
    ids = [l[3:].strip() for l in r.text.splitlines() if l.startswith("id:")]
    assert [e["id"] for e in evs] == ids and len(ids) == len(set(ids)) and len(evs) > 10
    assert {"stage_changed", "log", "artifact_created", "test_completed", "experiment_completed", "run_completed"} <= {e["type"] for e in evs}
    assert {"extracting", "planning", "implementing", "testing", "experimenting", "verifying", "reporting"} <= {e["stage"] for e in evs if e["type"] == "stage_changed"}
    for e in evs:
        assert set(e) == {"id", "run_id", "type", "stage", "message", "timestamp", "payload"}
    assert evs[-1]["type"] == "run_completed"
    k = len(evs) // 2
    after = client.get(f"/api/v1/runs/{rid}/events", headers={"Last-Event-ID": ids[k]})
    got = [json.loads(l[5:])["id"] for l in after.text.splitlines() if l.startswith("data:")]
    assert got == ids[k + 1:]
    q = client.get(f"/api/v1/runs/{rid}/events", params={"after": ids[-2]})
    assert [json.loads(l[5:])["id"] for l in q.text.splitlines() if l.startswith("data:")] == [ids[-1]]
    blob = r.text.lower()
    assert "api_key" not in blob and "traceback" not in blob


@requires_docker
def test_only_one_active_run_per_project(client, fault):
    pid, rid = start_run(client, "adam")
    r = client.post(f"/api/v1/projects/{pid}/runs", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "RUN_ACTIVE"
    assert client.delete(f"/api/v1/projects/{pid}").status_code == 409
    client.post(f"/api/v1/runs/{rid}/cancel")
    wait_run(client, rid)


@requires_docker
def test_delete_project_removes_everything(client):
    pid, rid = start_run(client, "focal_loss", max_experiments=0)
    wait_run(client, rid)
    assert client.delete(f"/api/v1/projects/{pid}").status_code == 204
    assert client.get(f"/api/v1/projects/{pid}").status_code == 404
    assert client.get(f"/api/v1/runs/{rid}").status_code == 404
