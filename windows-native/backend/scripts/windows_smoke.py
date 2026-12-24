"""Real Windows loopback check using only the offline provider and a disposable database."""
import io
import json
import os
import tempfile
import threading
import time
import zipfile
from pathlib import Path

import httpx
import uvicorn


def check():
    with tempfile.TemporaryDirectory(prefix="rf-native-smoke-") as folder:
        os.environ.update(STORAGE_DIR=folder, DATABASE_URL="", LLM_PROVIDER="offline", GEMINI_API_KEY="")
        from app.config import get_settings
        from app.database.session import reset_engine, session_scope
        from app.database.repositories import RecordRepo
        from app.main import app

        if get_settings().storage_dir != Path(folder) or get_settings().resolved_provider != "offline":
            raise RuntimeError("Smoke test requires isolated offline settings")
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8000,
                                               loop="asyncio", http="h11", access_log=False))
        worker = threading.Thread(target=server.run, daemon=True)
        worker.start()
        try:
            for _ in range(300):
                if server.started or not worker.is_alive():
                    break
                time.sleep(.1)
            if not server.started:
                raise RuntimeError("Could not start on port 8000")
            with httpx.Client(base_url="http://localhost:8000/api/v1", trust_env=False, timeout=30) as c:
                health = c.get("/health").raise_for_status().json()
                assert health["orchestration_available"] and health["llm_provider"] == "offline"
                print("Native HTTP ready. Docker available:", health["sandbox"]["available"])
                pre = c.options("/projects", headers={"Origin": "http://localhost:5173",
                                                      "Access-Control-Request-Method": "POST"})
                assert pre.headers["access-control-allow-origin"] == "http://localhost:5173"
                c.get("http://localhost:8000/openapi.json").raise_for_status()
                pid = c.post("/projects", json={"name": "native smoke"}).raise_for_status().json()["id"]
                # Deliberately unknown to the offline provider. No fabricated scientific results.
                pdf = Path("benchmarks/papers/layernorm_heldout.pdf")
                base = "/projects/" + pid
                c.post(base + "/paper", files={"file": (pdf.name, pdf.read_bytes(), "application/pdf")}).raise_for_status()
                rid = c.post(base + "/runs", json={}).raise_for_status().json()["id"]
                url = "/runs/" + rid
                with c.stream("GET", url + "/events") as response:
                    response.raise_for_status()
                    events = [json.loads(line[5:]) for line in response.iter_lines() if line.startswith("data:")]
                assert events[-1]["type"] == "run_completed" and events[-1]["payload"]["status"] == "partial"
                replay = c.get(url + "/events", headers={"Last-Event-ID": events[0]["id"]}).raise_for_status()
                assert [json.loads(line[5:]) for line in replay.text.splitlines() if line.startswith("data:")] == events[1:]
                report = c.get(url + "/report").raise_for_status().json()
                assert report["run_status"] == "partial" and not report["tests"] and not report["claims"]
                assert report["summary"]["tokens_used"] == 0
                with zipfile.ZipFile(io.BytesIO(c.get(url + "/download").raise_for_status().content)) as z:
                    assert z.testzip() is None and json.loads(z.read("results/tests.json")) == []
                with session_scope() as db:
                    snap = RecordRepo(db).get(rid, "workflow_checkpoint", "current")
                    assert snap["steps"] == 4 and snap["next_node"] is None
                print("PASS: upload, expected unsupported-paper partial result, four persisted steps, SSE replay and ZIP")
        finally:
            server.should_exit = True
            worker.join(20)
            reset_engine()
