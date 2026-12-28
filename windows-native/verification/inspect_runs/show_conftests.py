"""Read-only: every model-written tests/conftest.py in both stores, and whether it defines fixtures or anything beyond a profile."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from local_paths import EVIDENCE, STORAGE  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
for db in (EVIDENCE / "storage/reproforge.db", STORAGE / "reproforge.db"):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    q = ("select f.run_id, f.author, f.content from file_versions f join runs r on r.id=f.run_id "
         "where f.path='tests/conftest.py' and r.provider='gemini'")
    for rid, author, body in c.execute(q):
        fixtures = "fixture" in body
        print(f"{rid} author={author} fixtures={fixtures} lines={len(body.splitlines())}")
        print("   ", " | ".join(l.strip() for l in body.splitlines() if l.strip())[:300])
