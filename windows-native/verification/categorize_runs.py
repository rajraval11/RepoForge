"""Read-only: categorize every Gemini run (both stores) by root cause of non-completion."""
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import EVIDENCE, STORAGE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DBS = {"evidence": EVIDENCE / "storage/reproforge.db",
       "launcher": STORAGE / "reproforge.db"}

if len(sys.argv) > 1 and sys.argv[1] == "schema":
    c = sqlite3.connect(f"file:{DBS['evidence']}?mode=ro", uri=True)
    for (s,) in c.execute("select sql from sqlite_master where type='table'"):
        print(s)
    print(c.execute("select kind, count(*) from records group by kind").fetchall())
    sys.exit()

for name, db in DBS.items():
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    cols = [r[1] for r in c.execute("pragma table_info(runs)")]
    for run in c.execute("select * from runs order by created_at"):
        run = dict(run)
        rid = run["id"]
        kinds = defaultdict(list)
        for (k, d) in c.execute("select kind, data from records where run_id=? order by pk", (rid,)):
            kinds[k].append(json.loads(d))
        llm = kinds.get("llm_call", [])
        if run.get("provider") != "gemini":
            continue
        tests = Counter(t["status"] for t in kinds.get("test", []))
        diag = [(d["category"], d["recommendation"]) for d in kinds.get("diagnosis", [])]
        claims = Counter(v.get("verdict") for v in kinds.get("claim", []) + kinds.get("verdict", []))
        llm_err = Counter(("503" if "503" in (x.get("error") or "") else (x.get("error") or "")[:50])
                          for x in llm if not x.get("ok"))
        skip_msgs = Counter()
        for t in kinds.get("test", []):
            if t["status"] in ("skipped", "error", "failed"):
                a = (t.get("actual") or "")[:90].replace("\n", " ")
                skip_msgs[f"{t['status']}: {a}"] += 1
        print(f"[{name}] {rid} status={run.get('status')} err={(run.get('error') or '')[:100]!r}")
        print(f"   tests={dict(tests)} claims={dict(claims)} llm_fail={dict(llm_err)}")
        print(f"   diag={diag}")
        for m, n in skip_msgs.most_common(4):
            print(f"     {n}x {m}")
