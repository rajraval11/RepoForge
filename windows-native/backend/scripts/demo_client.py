"""Reproducible demo / live-SSE verification against a RUNNING backend (uvicorn).

    python scripts/demo_client.py benchmarks/papers/adam.pdf [--base http://localhost:8000/api/v1] [--cancel-after N]
                                  [--max-experiments 3] [--max-repairs 2] [--max-tokens 100000]

Prints events as they ARRIVE (timestamps prove incremental streaming), then verdicts, tokens and saves the ZIP.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import httpx

ap = argparse.ArgumentParser()
ap.add_argument("pdf")
ap.add_argument("--base", default="http://localhost:8000/api/v1")
ap.add_argument("--name", default=None)
ap.add_argument("--max-experiments", type=int, default=3)
ap.add_argument("--max-repairs", type=int, default=2)
ap.add_argument("--max-tokens", type=int, default=100000)
ap.add_argument("--max-runtime", type=int, default=900)
ap.add_argument("--cancel-after", type=int, default=0, help="cancel after N events, then resume (demonstrates both)")
ap.add_argument("--out", default="demo_output")
a = ap.parse_args()

c = httpx.Client(base_url=a.base, timeout=60)
pdf = Path(a.pdf)
print("health:", c.get("/health").json())
pid = c.post("/projects", json={"name": a.name or pdf.stem}).json()["id"]
r = c.post(f"/projects/{pid}/paper", files={"file": (pdf.name, pdf.read_bytes(), "application/pdf")})
r.raise_for_status()
run = c.post(f"/projects/{pid}/runs", json={"max_runtime_seconds": a.max_runtime, "max_repair_iterations": a.max_repairs,
                                             "max_experiments": a.max_experiments, "max_tokens": a.max_tokens}).raise_for_status().json()
rid = run["id"]
print(f"project {pid}  run {rid}\n")
t0 = time.time()


def stream(after=None):
    n, last_id, cancelled = 0, after, False
    headers = {"Last-Event-ID": after} if after else {}
    with httpx.stream("GET", f"{a.base}/runs/{rid}/events", headers=headers, timeout=None) as s:
        for line in s.iter_lines():
            if line.startswith("id:"):
                last_id = line[3:].strip()
            elif line.startswith("data:"):
                ev = json.loads(line[5:])
                n += 1
                print(f"[{time.time() - t0:6.1f}s] {ev['type']:20s} {(ev['stage'] or '-'):13s} {ev['message'][:110]}", flush=True)
                if after is None and a.cancel_after and n == a.cancel_after and not cancelled:
                    cancelled = True
                    print("          >>> requesting cancellation", flush=True)
                    c.post(f"/runs/{rid}/cancel")
    return last_id


last = stream()
if a.cancel_after:
    while c.get(f"/runs/{rid}").json()["status"] not in ("cancelled", "completed", "partial", "failed"):
        time.sleep(0.5)
    st = c.get(f"/runs/{rid}").json()["status"]
    print(f"\nstatus after cancel request: {st}")
    if st == "cancelled":
        print(">>> resuming from checkpoint\n", flush=True)
        for _ in range(20):
            response = c.post(f"/runs/{rid}/resume")
            if response.status_code != 409 or response.json()["error"]["code"] != "RUN_ACTIVE":
                break
            time.sleep(0.25)
        response.raise_for_status()
        stream(last)

run = c.get(f"/runs/{rid}").json()
print(f"\n=== FINAL: {run['status']}  error={run['error']}")
print("claims:")
for cl in c.get(f"/runs/{rid}/claims").json():
    print(f"  {cl['verdict']:38s} p.{cl['source_page']}  {cl['statement'][:85]}")
tests = c.get(f"/runs/{rid}/tests").json()
print(f"tests: {sum(t['status'] == 'passed' for t in tests)} passed / {sum(t['status'] in ('failed', 'error') for t in tests)} failed / "
      f"{sum(t['status'] == 'skipped' for t in tests)} skipped")
for e in c.get(f"/runs/{rid}/experiments").json():
    print(f"experiment {e['id']}: {e['status']}  valid_comparison={e['comparison_valid']}  {(e['conclusion'] or '')[:120]}")
rep = c.get(f"/runs/{rid}/report").json()
print("LLM usage:", json.dumps(rep["summary"]["llm"]))
print("limitations:", *[f"\n  - {x[:160]}" for x in rep["limitations"][:6]])
Path(a.out).mkdir(exist_ok=True)
z = Path(a.out) / f"{rid}.zip"
z.write_bytes(c.get(f"/runs/{rid}/download").raise_for_status().content)
print(f"\npackage saved: {z} ({z.stat().st_size} bytes)   report: {a.base}/runs/{rid}/report?format=html")
sys.exit(0 if run["status"] in ("completed", "partial") else 1)
