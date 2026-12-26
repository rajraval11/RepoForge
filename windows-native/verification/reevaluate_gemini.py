"""Re-score every recorded Gemini run under the CURRENT verdict rules, read-only, from a temporary copy of the evidence DB.

Applies today's classification (no-assertion failures -> error; reviewer-rejected tests excluded) to the stored raw test
records, so earlier runs are judged by the same rules as later ones. Writes verification/gemini-reevaluation.json.
"""
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import EVIDENCE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.agents.verification import VerificationAgent  # noqa: E402
from app.services.test_runner import _TEST_SETUP_DEFECT  # noqa: E402

src = EVIDENCE / "storage"
files = [src / n for n in ("reproforge.db", "reproforge.db-wal", "reproforge.db-shm") if (src / n).exists()]
before = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
tmp = Path(tempfile.mkdtemp(prefix="rf-gem-re-"))
for f in files:
    shutil.copy2(f, tmp / f.name)
con = sqlite3.connect(f"file:{tmp / 'reproforge.db'}?mode=ro", uri=True)
rec = lambda rid, k: [json.loads(r[0]) for r in con.execute("select data from records where run_id=? and kind=? order by pk", (rid, k))]  # noqa: E731
out = []
for rid, status, provider in con.execute("select id, status, provider from runs order by created_at").fetchall():
    claims = rec(rid, "claim")
    if not claims or provider != "gemini":
        continue
    tests = [dict(t, status="error") if t["status"] == "failed" and _TEST_SETUP_DEFECT.search(t.get("error") or t.get("actual") or "")
             else t for t in rec(rid, "test")]
    invalid = VerificationAgent.invalidated_tests(rec(rid, "test_review"), rec(rid, "test_amendment"), tests)
    new = VerificationAgent.compute_verdicts([dict(c) for c in claims], tests, rec(rid, "experiment"), False, invalid)
    out.append({"run_id": rid, "status": status, "stored": {c["id"]: c["verdict"] for c in claims},
                "current_rules": {n["id"]: n["verdict"] for n in new},
                "changed": sum(c["verdict"] != n["verdict"] for c, n in zip(claims, new))})
con.close()
shutil.rmtree(tmp, ignore_errors=True)
after = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
assert before == after, "evidence DB changed"
Path(__file__).with_name("gemini-reevaluation.json").write_text(json.dumps({"original_unchanged": True, "runs": out}, indent=2))
for r in out:
    print(r["run_id"], r["status"], "changed", r["changed"], {k: (r["stored"][k], v) for k, v in r["current_rules"].items() if r["stored"][k] != v})
