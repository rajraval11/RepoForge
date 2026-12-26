"""Read-only: test records of one run in the native dev DB (backend/storage)."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import STORAGE  # noqa: E402

db = STORAGE / "reproforge.db"
c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
for (d,) in c.execute("select data from records where run_id=? and kind='test' order by pk", (sys.argv[1],)):
    t = json.loads(d)
    print(t["name"], t["status"], repr((t.get("actual") or "")[:160]))
for (d,) in c.execute("select data from records where run_id=? and kind='diagnosis' order by pk", (sys.argv[1],)):
    x = json.loads(d)
    print("DIAG", x["category"], x["recommendation"], x["evidence"][:2])
