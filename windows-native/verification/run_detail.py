"""Read-only: test_run logs, diagnoses, generation fixes and reviews for one run (searches both stores)."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import EVIDENCE, STORAGE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
rid = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
for db in (EVIDENCE / "storage/reproforge.db", STORAGE / "reproforge.db"):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = c.execute("select kind, data from records where run_id=? order by pk", (rid,)).fetchall()
    if not rows:
        continue
    for k, d in rows:
        x = json.loads(d)
        if k == "test_run":
            print("== test_run", {kk: x.get(kk) for kk in ("status", "infra_error", "exit_code", "attempt")})
            for kk in ("stdout", "stderr", "log", "output"):
                if x.get(kk):
                    print(f"-- {kk} (tail)\n{str(x[kk])[-n:]}")
        elif k in ("diagnosis", "test_generation_fix", "test_review", "test_amendment", "repair"):
            s = json.dumps(x)
            print(f"== {k}: {s[:n]}")
    for (p, v, a, r) in c.execute("select path, version, author, reason from file_versions where run_id=? order by pk", (rid,)):
        print("FILE", p, v, a, r[:100])
