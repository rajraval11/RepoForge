"""Re-evaluate historical verdicts with the current rules, using TEMPORARY COPIES only.

The original database files are hashed before and after; the script fails if anything changed. Nothing is written back.
Output: verification/historical-reevaluation.json
"""
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import HISTORICAL_STORAGE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.agents.verification import VerificationAgent  # noqa: E402
from app.services.experiment_runner import comparison_outcome  # noqa: E402

ORIG = HISTORICAL_STORAGE
if not (ORIG / "reproforge.db").is_file():
    raise SystemExit("Historical evidence is not installed on this PC.")
files = [ORIG / n for n in ("reproforge.db", "reproforge.db-wal", "reproforge.db-shm") if (ORIG / n).exists()]


def digest():
    return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}


before = digest()
tmp = Path(tempfile.mkdtemp(prefix="rf-history-"))
for f in files:
    shutil.copy2(f, tmp / f.name)
con = sqlite3.connect(f"file:{tmp / 'reproforge.db'}?mode=ro", uri=True)  # read-only even on the copy
runs = con.execute("select id, project_id, status, provider from runs order by created_at").fetchall()


def records(rid, kind):
    return [json.loads(r[0]) for r in con.execute("select data from records where run_id=? and kind=? order by pk", (rid, kind))]


out = []
for rid, pid, status, provider in runs:
    claims, tests, exps = records(rid, "claim"), records(rid, "test"), records(rid, "experiment")
    if not claims:
        continue
    new = VerificationAgent.compute_verdicts([dict(c) for c in claims], tests, exps, False)
    changes = [{"claim": c["id"], "stored": c.get("verdict"), "current_rules": n["verdict"], "evidence": n["evidence_summary"]}
               for c, n in zip(claims, new)]
    out.append({"run_id": rid, "status": status, "provider": provider,
                "tests": {s: sum(t["status"] == s for t in tests) for s in ("passed", "failed", "error", "skipped")},
                "experiment_comparisons": {e["id"]: comparison_outcome(e)["status"] for e in exps},
                "claims_changed": sum(c["stored"] != c["current_rules"] for c in changes), "claims": changes})
con.close()
after = digest()
assert before == after, "ORIGINAL DATABASE CHANGED"
shutil.rmtree(tmp, ignore_errors=True)
report = {"source": str(ORIG / "reproforge.db"), "original_sha256_unchanged": before == after, "sha256": before, "runs": out}
dest = Path(__file__).with_name("historical-reevaluation.json")
dest.write_text(json.dumps(report, indent=2))
for r in out:
    print(f"{r['run_id']} {r['status']:9s} {r['provider'] or '-':18s} tests={r['tests']} changed={r['claims_changed']}/{len(r['claims'])}")
    for c in r["claims"]:
        if c["stored"] != c["current_rules"]:
            print(f"    {c['claim']}: {c['stored']} -> {c['current_rules']}  [{c['evidence'][:110]}]")
print("original database unchanged:", before == after, "| wrote", dest)
