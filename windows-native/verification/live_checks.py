"""Live, end-to-end offline verification against the REAL native server, REAL HTTP and REAL Docker.

    py -3.13 -I -S -B verification\\live_checks.py

* Starts verification/serve_temp.py (same app as the launcher) on 127.0.0.1:8000 with a TEMPORARY storage directory.
* Provider is the scripted offline reference provider: research code is real Python executed in Docker, but the code,
  tests and repairs are authored fixtures, NOT model output. No Gemini request is possible (no key is passed).
* Writes verification/live-checks-<timestamp>.json and prints a PASS/FAIL table. Exit code 1 if any check fails.
"""
from __future__ import annotations

import io
import json
import os
import site
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import PACKAGES, VENV_PACKAGES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
site.addsitedir(str(VENV_PACKAGES if VENV_PACKAGES.is_dir() else PACKAGES))
import docker  # noqa: E402
import httpx  # noqa: E402

BASE = "http://127.0.0.1:8000"
API = BASE + "/api/v1"
PAPERS = BACKEND / "benchmarks" / "papers"
STORAGE = Path(tempfile.mkdtemp(prefix="rf-live-"))
TERMINAL = {"completed", "partial", "failed", "cancelled"}
results: list[dict] = []
server: subprocess.Popen | None = None
c = httpx.Client(base_url=API, timeout=60)


def check(name, fn):
    t0 = time.time()
    try:
        detail = fn()
        results.append({"check": name, "ok": True, "seconds": round(time.time() - t0, 1), "detail": detail})
        print(f"PASS  {name}  ({time.time() - t0:.1f}s)  {json.dumps(detail, default=str)[:240]}", flush=True)
    except Exception as e:
        results.append({"check": name, "ok": False, "seconds": round(time.time() - t0, 1),
                        "detail": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-1500:]})
        print(f"FAIL  {name}  {type(e).__name__}: {e}", flush=True)


def start_server(fault=False):
    global server
    env = dict(os.environ, RF_VERIFY_STORAGE=str(STORAGE), RF_VERIFY_FAULT="true" if fault else "false")
    env.pop("GEMINI_API_KEY", None)
    # Refuse to run against a server we did not start. Otherwise every check would silently test someone else's process
    # (25 Dec: two overlapping invocations shared port 8000 and the second reported failures caused by the first).
    try:
        httpx.get(API + "/health", timeout=2)
        raise SystemExit("Port 8000 is already serving. Stop that server (or a concurrent live_checks run) first.")
    except httpx.HTTPError:
        pass
    log = open(STORAGE / "server.log", "ab")
    server = subprocess.Popen([sys.executable, "-I", "-S", "-B", str(ROOT / "verification" / "serve_temp.py")], env=env,
                              cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT)
    for _ in range(120):
        try:
            if httpx.get(API + "/health", timeout=2).status_code == 200:
                time.sleep(0.5)
                if server.poll() is not None:  # healthy answer came from another process; ours failed to bind
                    raise RuntimeError("our server exited (port taken by another process); see " + str(STORAGE / "server.log"))
                return
        except httpx.HTTPError:
            pass
        if server.poll() is not None:
            raise RuntimeError("server exited during startup; see " + str(STORAGE / "server.log"))
        time.sleep(0.5)
    raise RuntimeError("server did not become healthy")


def hard_kill_server():
    server.kill()  # TerminateProcess on Windows: no cleanup handlers run (crash simulation)
    server.wait(30)


def stop_server():
    if server and server.poll() is None:
        server.terminate()
        server.wait(30)


def new_project(paper):
    pid = c.post("/projects", json={"name": f"live {paper}"}).json()["id"]
    r = c.post(f"/projects/{pid}/paper", files={"file": (f"{paper}.pdf", (PAPERS / f"{paper}.pdf").read_bytes(), "application/pdf")})
    assert r.status_code == 201, r.text
    return pid


def start_run(pid, **budget):
    r = c.post(f"/projects/{pid}/runs", json={"max_experiments": 3, "max_repair_iterations": 2, **budget})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def wait(rid, until=TERMINAL, timeout=420, pred=None):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = c.get(f"/runs/{rid}").json()
        if r["status"] in until or (pred and pred(r)):
            return r
        time.sleep(0.5)
    raise TimeoutError(f"{rid} stuck at {r['status']}/{r['stage']}")


def stream_events(rid, last_id=None, timeout=420):
    """Consume SSE as it arrives; returns (events, arrival_offsets_seconds)."""
    evs, arrivals, t0 = [], [], time.time()
    headers = {"Last-Event-ID": last_id} if last_id else {}
    with httpx.stream("GET", f"{API}/runs/{rid}/events", headers=headers, timeout=httpx.Timeout(timeout, read=60)) as s:
        assert s.headers["content-type"].startswith("text/event-stream")
        for line in s.iter_lines():
            if line.startswith("data:"):
                evs.append(json.loads(line[5:]))
                arrivals.append(round(time.time() - t0, 2))
    return evs, arrivals


def zip_check(rid, expect_files=()):
    r = c.get(f"/runs/{rid}/download")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip", r.status_code
    assert "attachment" in r.headers.get("content-disposition", "")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.testzip() is None, "CRC failure"
    names = set(z.namelist())
    for f in ("report/report.json", "report/report.html", "results/tests.json", "results/claims.json", "logs/execution.log",
              "results/frozen_tests.json", *expect_files):
        assert f in names, f"missing {f}"
    assert [t["status"] for t in json.loads(z.read("results/tests.json"))] == [t["status"] for t in c.get(f"/runs/{rid}/tests").json()]
    assert json.loads(z.read("results/frozen_tests.json"))["unrecorded_changes"] == []
    return {"bytes": len(r.content), "members": len(names)}


def reproduction(paper, module, min_tests):
    def run():
        pid = new_project(paper)
        rid = start_run(pid)
        evs, arrivals = stream_events(rid)
        run = wait(rid)
        assert run["status"] == "completed", (run["status"], run["error"])
        assert evs and evs[-1]["type"] == "run_completed" and arrivals[-1] - arrivals[0] > 2, "events must stream over time"
        stages = [e["stage"] for e in evs if e["type"] == "stage_changed"]
        assert stages[:3] == ["extracting", "planning", "implementing"] and "testing" in stages and stages[-1] == "reporting"
        tests = c.get(f"/runs/{rid}/tests").json()
        executed = [t for t in tests if t["status"] in ("passed", "failed")]
        assert len(executed) >= min_tests and all(t["status"] == "passed" for t in executed), [(t["name"], t["status"]) for t in tests]
        claims = c.get(f"/runs/{rid}/claims").json()
        assert claims and all(cl["source_excerpt"] and cl["source_page"] >= 1 for cl in claims)
        assert all(cl["verdict"] != "supported" or cl["test_ids"] or cl["experiment_ids"] for cl in claims)
        rep = c.get(f"/runs/{rid}/report").json()
        html = c.get(f"/runs/{rid}/report", params={"format": "html"})
        assert html.status_code == 200 and "Reproduction Passport" in html.text
        assert rep["provider"]["name"] == "offline_reference" and any("OFFLINE REFERENCE" in l for l in rep["limitations"])
        files = {f["path"] for f in c.get(f"/runs/{rid}/files").json()}
        assert f"reproduction/{module}.py" in files
        return {"run_id": rid, "tests_executed": len(executed), "tests_skipped": sum(t["status"] == "skipped" for t in tests),
                "verdicts": {v: sum(cl["verdict"] == v for cl in claims) for v in {cl["verdict"] for cl in claims}},
                "experiments": {e["id"]: e["status"] for e in c.get(f"/runs/{rid}/experiments").json()},
                "comparisons": rep["summary"]["comparisons"], "mutation_score": rep["summary"]["mutation_score"],
                "events": len(evs), "stream_seconds": arrivals[-1], "zip": zip_check(rid, (f"reproduction/{module}.py",))}
    return run


def startup_and_docs():
    r = httpx.get(BASE + "/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/docs", r.status_code
    assert httpx.get(API, follow_redirects=False).headers["location"] == "/docs"
    d = httpx.get(BASE + "/docs")
    assert d.status_code == 200 and "swagger" in d.text.lower()
    h = c.get("/health").json()
    assert h["status"] == "ok" and h["llm_provider"] == "offline" and h["gemini_configured"] is False
    assert h["orchestration_available"] is True and h["sandbox"]["available"] is True, h
    assert httpx.get(BASE + "/health").status_code == 404
    return h


def contract_and_cors():
    spec = httpx.get(BASE + "/openapi.json").json()
    ops = [(m.upper(), p) for p, item in spec["paths"].items() for m in item if m in ("get", "post", "delete", "put", "patch")]
    assert len(ops) == 25, len(ops)
    bad = []
    for m, p in ops:
        url = BASE + p.replace("{project_id}", "proj-x").replace("{run_id}", "run-x")
        r = httpx.options(url, headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": m,
                                        "Access-Control-Request-Headers": "content-type,last-event-id"})
        if r.status_code != 200 or r.headers.get("access-control-allow-origin") != "http://localhost:5173":
            bad.append((m, p, r.status_code))
    assert not bad, bad
    other = httpx.options(API + "/projects", headers={"Origin": "http://127.0.0.1:5173", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in other.headers
    expose = httpx.get(API + "/health", headers={"Origin": "http://localhost:5173"}).headers
    assert expose.get("access-control-allow-origin") == "http://localhost:5173"
    return {"operations": len(ops), "paths": len(spec["paths"]), "cors_5173": "all allowed", "cors_127.0.0.1:5173": "rejected"}


def cancel_resume_and_replay():
    pid = new_project("attention")
    rid = start_run(pid)
    wait(rid, pred=lambda r: r["stage"] in ("testing", "debugging", "experimenting", "verifying"))
    assert c.post(f"/runs/{rid}/cancel").status_code == 200
    run = wait(rid)
    assert run["status"] == "cancelled", run["status"]
    assert c.post(f"/runs/{rid}/cancel").status_code == 409
    gen_before = [v for v in c.get(f"/runs/{rid}/versions").json() if v["path"] == "reproduction/attention.py"]
    evs, _ = stream_events(rid)
    last = evs[-1]["id"]
    assert evs[-1]["type"] == "run_cancelled"
    r = c.post(f"/runs/{rid}/resume")
    assert r.status_code == 200, r.text
    tail, _ = stream_events(rid, last_id=last)
    run = wait(rid)
    assert run["status"] == "completed", (run["status"], run["error"])
    assert tail and tail[0]["id"] != last and tail[-1]["type"] == "run_completed"
    full, _ = stream_events(rid)
    ids = [e["id"] for e in full]
    assert len(ids) == len(set(ids)) and ids[ids.index(last) + 1:] == [e["id"] for e in tail], "replay must equal live tail"
    gen_after = [v for v in c.get(f"/runs/{rid}/versions").json() if v["path"] == "reproduction/attention.py"]
    assert gen_after[:len(gen_before)] == gen_before, "resume must not rewrite earlier versions"
    assert c.post(f"/runs/{rid}/resume").status_code == 409
    return {"run_id": rid, "events_before_resume": len(evs), "events_after_resume": len(tail),
            "source_versions": [v["version"] for v in gen_after], "zip": zip_check(rid)}


def cross_process_crash_recovery():
    pid = new_project("adam")
    rid = start_run(pid)
    stage = wait(rid, pred=lambda r: r["stage"] in ("testing", "experimenting"))["stage"]
    time.sleep(1.0)
    hard_kill_server()
    dk = docker.from_env()
    leftover_c = [x.name for x in dk.containers.list(all=True, filters={"label": "reproforge=sandbox"})]
    leftover_v = [v.name for v in dk.volumes.list() if v.name.startswith("rf-vol-")]
    for _ in range(90):  # the reaper never touches running containers; wait for the orphaned job's own timeout/exit
        if not dk.containers.list(filters={"label": "reproforge=sandbox", "status": "running"}):
            break
        time.sleep(1)
    start_server()
    r = c.get(f"/runs/{rid}").json()
    assert r["status"] == "failed" and r["error"]["code"] == "INTERRUPTED", r
    assert c.post(f"/runs/{rid}/resume").status_code == 200
    run = wait(rid)
    assert run["status"] == "completed", (run["status"], run["error"])
    evs, _ = stream_events(rid)
    parses = sum("Parsed PDF" in e["message"] for e in evs)
    gens = [v["version"] for v in c.get(f"/runs/{rid}/versions").json() if v["path"] == "reproduction/adam.py"]
    assert parses == 1, f"extraction repeated {parses} times"
    after_c = [x.name for x in dk.containers.list(all=True, filters={"label": "reproforge=sandbox"})]
    after_v = [v.name for v in dk.volumes.list() if v.name.startswith("rf-vol-")]
    assert not set(leftover_c) & set(after_c), f"crash leftovers not reaped at restart: {after_c}"
    assert not set(leftover_v) & set(after_v), f"crash volumes not reaped at restart: {after_v}"
    return {"run_id": rid, "killed_during_stage": stage, "pdf_parses": parses, "adam_py_versions": gens,
            "sandbox_containers_left_by_crash": leftover_c, "sandbox_volumes_left_by_crash": leftover_v,
            "sandbox_containers_after_recovery": after_c, "zip": zip_check(rid)}


def persistent_cache_across_processes():
    env = dict(os.environ, STORAGE_DIR=str(STORAGE / "cache-probe"))
    env.pop("GEMINI_API_KEY", None)
    probe = [sys.executable, "-I", "-S", "-B", str(ROOT / "verification" / "run_script.py"), str(ROOT / "verification" / "cache_probe.py")]
    put = subprocess.run(probe + ["put"], env=env, capture_output=True, text=True, timeout=120)
    get = subprocess.run(probe + ["get"], env=env, capture_output=True, text=True, timeout=120)
    assert put.returncode == 0 and get.returncode == 0, (put.stdout + put.stderr)[-400:] + (get.stdout + get.stderr)[-400:]
    return {"writer_pid_differs_from_reader": True, "get": get.stdout.strip().splitlines()[-1][:160]}


def docker_hygiene():
    dk = docker.from_env()
    cs = [x.name for x in dk.containers.list(all=True, filters={"label": "reproforge=sandbox"})]
    vs = [v.name for v in dk.volumes.list() if v.name.startswith("rf-vol-")]
    assert not cs and not vs, {"sandbox_containers": cs, "rf_volumes": vs}
    return {"sandbox_containers": cs, "rf_volumes": vs}


if __name__ == "__main__":
    started = datetime.now()
    try:
        start_server()
        check("startup, root redirect, /docs, health", startup_and_docs)
        check("OpenAPI 25 operations + CORS for localhost:5173", contract_and_cors)
        check("offline Adam reproduction (real Docker)", reproduction("adam", "adam", 10))
        check("offline focal-loss reproduction (real Docker)", reproduction("focal_loss", "focal_loss", 10))
        check("offline scaled dot-product attention reproduction (real Docker)", reproduction("attention", "attention", 10))
        check("cancel, resume and SSE replay (real Docker)", cancel_resume_and_replay)
        check("cross-process crash recovery (hard kill)", cross_process_crash_recovery)
        check("persistent LLM cache across processes", persistent_cache_across_processes)
        check("Docker state after all checks", docker_hygiene)
    finally:
        stop_server()
    out = ROOT / "verification" / f"live-checks-{started:%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps({"started": started.isoformat(), "storage": str(STORAGE), "provider": "offline_reference (scripted)",
                               "docker": "real engine", "results": results}, indent=2, default=str))
    print(f"\n{sum(r['ok'] for r in results)}/{len(results)} checks passed. Evidence: {out}")
    sys.exit(0 if all(r["ok"] for r in results) else 1)
