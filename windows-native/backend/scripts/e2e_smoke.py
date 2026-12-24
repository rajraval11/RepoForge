"""End-to-end smoke test through the real HTTP API (TestClient). Usage: python scripts/e2e_smoke.py adam [--fault]"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

tmp = tempfile.mkdtemp(prefix="rf-e2e-")
os.environ["STORAGE_DIR"] = tmp
os.environ["DATABASE_URL"] = ""
os.environ["LLM_PROVIDER"] = "gemini" if "--gemini" in sys.argv else "offline"
if "--fault" in sys.argv and "--gemini" not in sys.argv:
    os.environ["OFFLINE_FAULT_INJECTION"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

name = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "adam"
budgets = {"max_runtime_seconds": 900, "max_repair_iterations": 2, "max_experiments": 3, "max_tokens": 100000}
with TestClient(app) as c:
    print("health", c.get("/api/v1/health").json())
    p = c.post("/api/v1/projects", json={"name": f"{name} demo", "objective": None}).json()
    pid = p["id"]
    pdf = (Path("benchmarks/papers") / f"{name}.pdf").read_bytes()
    r = c.post(f"/api/v1/projects/{pid}/paper", files={"file": (f"{name}.pdf", pdf, "application/pdf")})
    print("upload", r.status_code, r.json().get("paper_filename"))
    run = c.post(f"/api/v1/projects/{pid}/runs", json=budgets).raise_for_status().json()
    rid = run["id"]
    print("run", rid, run["status"])
    t0 = time.time()
    last = None
    while time.time() - t0 < 600:
        r = c.get(f"/api/v1/runs/{rid}").json()
        if (r["status"], r["stage"]) != last:
            last = (r["status"], r["stage"])
            print(f"  [{time.time() - t0:5.1f}s] {r['status']} / {r['stage']} progress={r['progress']}")
        if r["status"] in ("completed", "partial", "failed", "cancelled"):
            break
        time.sleep(1)
    print("FINAL", json.dumps({k: r[k] for k in ("status", "error", "summary", "usage")}, indent=1))
    for kind in ("claims", "tests", "experiments", "assumptions"):
        items = c.get(f"/api/v1/runs/{rid}/{kind}").json()
        print(kind, len(items))
        for it in items:
            if kind == "claims":
                print("   ", it["id"], it["verdict"], "|", it["explanation"][:100] if it["explanation"] else None)
            elif kind == "tests":
                if it["status"] != "passed":
                    print("   ", it["name"], it["status"], (it["actual"] or "")[:80])
            elif kind == "experiments":
                print("   ", it["id"], it["status"], "valid=", it["comparison_valid"], "|", (it["conclusion"] or "")[:150])
            else:
                print("   ", it["id"], it["status"], "|", (it["uncertainty"] or "")[:80])
    print("versions", [(v["path"], v["version"], v["author"]) for v in c.get(f"/api/v1/runs/{rid}/versions").json() if v["role"] == "source"])
    ev = c.get(f"/api/v1/runs/{rid}/events")
    print("events", ev.status_code, ev.text.count("\nid:") + (1 if ev.text.startswith("id:") else 0))
    rep = c.get(f"/api/v1/runs/{rid}/report").json()
    print("LLM", json.dumps(rep["summary"]["llm"]))
    print("AMENDMENTS", len(rep["test_amendments"]), "DIAGNOSES", [d["category"] for d in rep["diagnoses"]])
    z = c.get(f"/api/v1/runs/{rid}/download")
    print("zip", z.status_code, len(z.content))
    if z.status_code == 200:
        Path(tmp, "pkg.zip").write_bytes(z.content)
print("storage:", tmp)
