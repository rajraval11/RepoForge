"""Exact field-level check of the shared API contract (names, types, null-vs-fabricated) against a real finished run."""
import re

import pytest

from ..conftest import requires_docker, start_run, wait_run

ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")

PROJECT = {"id", "name", "objective", "created_at", "updated_at", "paper_filename", "latest_run_id", "status"}
CLAIM = {"id", "statement", "source_page", "source_excerpt", "equation_ids", "implementation_paths", "test_ids", "experiment_ids", "verdict", "explanation"}
EXPERIMENT = {"id", "hypothesis", "configuration", "dataset", "seed", "status", "metrics", "reported_metrics", "comparison_valid",
              "runtime_seconds", "logs", "conclusion"}
TEST = {"id", "name", "category", "claim_ids", "status", "expected", "actual", "duration_ms", "error"}
ASSUMPTION = {"id", "description", "source_evidence", "chosen_interpretation", "alternatives", "risk_level", "status",
              "experiment_ids", "observed_impact", "uncertainty"}
VERDICTS = {"supported", "contradicted_under_tested_conditions", "partially_supported", "inconclusive", "not_tested"}
RUN_STATUS = {"queued", "running", "completed", "partial", "failed", "cancelled"}
STAGES = {"extracting", "planning", "implementing", "testing", "debugging", "experimenting", "verifying", "reporting"}


@pytest.fixture(scope="module")
def finished(client):
    pid, rid = start_run(client, "focal_loss", max_experiments=2)
    run = wait_run(client, rid)
    assert run["status"] == "completed"
    return pid, rid


@requires_docker
def test_project_and_run_shapes(client, finished):
    pid, rid = finished
    p = client.get(f"/api/v1/projects/{pid}").json()
    assert set(p) == PROJECT and ISO.match(p["created_at"]) and ISO.match(p["updated_at"]) and p["latest_run_id"] == rid
    assert client.get("/api/v1/projects").json()[0].keys() == PROJECT
    r = client.get(f"/api/v1/runs/{rid}").json()
    assert r["status"] in RUN_STATUS and r["stage"] in STAGES | {None} and 0 <= r["progress"] <= 1
    assert {"id", "project_id", "status", "stage", "progress", "config", "usage", "error", "created_at", "updated_at"} <= set(r)
    assert set(r["config"]) == {"max_runtime_seconds", "max_repair_iterations", "max_experiments", "max_tokens", "objective"}
    assert client.get(f"/api/v1/projects/{pid}/runs").json()[0]["id"] == rid


@requires_docker
def test_artifact_shapes(client, finished):
    _, rid = finished
    for c in client.get(f"/api/v1/runs/{rid}/claims").json():
        assert set(c) == CLAIM and c["verdict"] in VERDICTS and isinstance(c["source_page"], int) and c["source_excerpt"]
        assert all(isinstance(x, str) for x in c["equation_ids"] + c["test_ids"] + c["experiment_ids"] + c["implementation_paths"])
    tests = client.get(f"/api/v1/runs/{rid}/tests").json()
    assert tests and all(set(t) == TEST for t in tests)
    exps = client.get(f"/api/v1/runs/{rid}/experiments").json()
    assert exps and all(set(e) == EXPERIMENT for e in exps)
    done = [e for e in exps if e["status"] == "completed"][0]
    assert isinstance(done["metrics"], dict) and isinstance(done["runtime_seconds"], float)
    skipped = [e for e in exps if e["status"] == "skipped"]
    assert all(e["metrics"] is None and e["runtime_seconds"] is None and e["seed"] is None for e in skipped)  # null, never fabricated 0
    assert all(set(a) == ASSUMPTION for a in client.get(f"/api/v1/runs/{rid}/assumptions").json())
    g = client.get(f"/api/v1/runs/{rid}/graph").json()
    assert set(g) == {"nodes", "edges"} and all(set(n) == {"id", "type", "label", "data"} for n in g["nodes"])
    assert all(set(e) == {"id", "source", "target", "relationship"} for e in g["edges"])
    files = client.get(f"/api/v1/runs/{rid}/files").json()
    assert {"reproduction/focal_loss.py", "tests/test_focal_loss.py"} <= {f["path"] for f in files}
    assert all(isinstance(v["version"], int) for v in client.get(f"/api/v1/runs/{rid}/versions").json())


@requires_docker
def test_download_is_a_valid_zip_with_actual_results(client, finished):
    import io
    import json
    import zipfile
    _, rid = finished
    r = client.get(f"/api/v1/runs/{rid}/download")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.testzip() is None
    tests = json.loads(z.read("results/tests.json"))
    api = client.get(f"/api/v1/runs/{rid}/tests").json()
    assert [t["status"] for t in tests] == [t["status"] for t in api]  # package == API == executed results


def test_cors_preflight_for_frontend_origins(client):
    for origin in ("http://localhost:5173",):
        r = client.options("/api/v1/projects", headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                                                        "Access-Control-Request-Headers": "content-type"})
        assert r.status_code == 200 and r.headers["access-control-allow-origin"] == origin
    for other in ("http://evil.example", "http://localhost:3000"):  # 3000 belonged to the retired Express server
        bad = client.options("/api/v1/projects", headers={"Origin": other, "Access-Control-Request-Method": "POST"})
        assert "access-control-allow-origin" not in bad.headers


def test_openapi_exposes_the_agreed_contract(client):
    spec = client.get("/openapi.json").json()
    paths = spec["paths"]
    expected = {("GET", "/api/v1/projects"), ("POST", "/api/v1/projects"), ("GET", "/api/v1/projects/{project_id}"),
                ("DELETE", "/api/v1/projects/{project_id}"), ("POST", "/api/v1/projects/{project_id}/paper"),
                ("POST", "/api/v1/projects/{project_id}/dataset"), ("GET", "/api/v1/projects/{project_id}/paper"),
                ("GET", "/api/v1/projects/{project_id}/extraction"), ("POST", "/api/v1/projects/{project_id}/runs"),
                ("GET", "/api/v1/projects/{project_id}/runs"), ("GET", "/api/v1/runs/{run_id}"), ("POST", "/api/v1/runs/{run_id}/cancel"),
                ("POST", "/api/v1/runs/{run_id}/resume"), ("GET", "/api/v1/runs/{run_id}/events"), ("GET", "/api/v1/runs/{run_id}/claims"),
                ("GET", "/api/v1/runs/{run_id}/graph"), ("GET", "/api/v1/runs/{run_id}/files"), ("GET", "/api/v1/runs/{run_id}/file"),
                ("GET", "/api/v1/runs/{run_id}/versions"), ("GET", "/api/v1/runs/{run_id}/tests"), ("GET", "/api/v1/runs/{run_id}/experiments"),
                ("GET", "/api/v1/runs/{run_id}/assumptions"), ("GET", "/api/v1/runs/{run_id}/report"), ("GET", "/api/v1/runs/{run_id}/download")}
    for method, path in expected:
        assert method.lower() in paths.get(path, {}), (method, path)
