"""Exact Gemini token accounting from persisted per-attempt telemetry in BOTH stores (read-only)."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import EVIDENCE, STORAGE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
stores = {"harness": EVIDENCE / "storage" / "reproforge.db",
          "launcher (HTTP demo)": STORAGE / "reproforge.db"}
grand = {"runs": 0, "attempts": 0, "failed": 0, "cache_hits": 0, "prompt": 0, "output": 0, "saved": 0}
for name, db in stores.items():
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    runs = c.execute("select id, status from runs where provider='gemini' order by created_at").fetchall()
    tot = dict.fromkeys(grand, 0)
    for rid, status in runs:
        calls = [json.loads(d) for (d,) in c.execute("select data from records where run_id=? and kind='llm_call'", (rid,))]
        real = [x for x in calls if not x.get("cache_hit")]
        p = sum(x.get("prompt_tokens") or 0 for x in real)
        o = sum(x.get("output_tokens") or 0 for x in real)
        tot["runs"] += 1
        tot["attempts"] += len(real)
        tot["failed"] += sum(not x.get("ok") for x in real)
        tot["cache_hits"] += sum(bool(x.get("cache_hit")) for x in calls)
        tot["saved"] += sum((x.get("saved_prompt_tokens") or 0) + (x.get("saved_output_tokens") or 0) for x in calls)
        tot["prompt"] += p
        tot["output"] += o
        print(f"  {name:22s} {rid} {status:9s} tokens={p + o:6d} attempts={len(real)}")
    print(f"{name}: {tot}")
    for k in grand:
        grand[k] += tot[k]
print("ALL WORKFLOW RUNS:", grand, "total tokens =", grand["prompt"] + grand["output"])
