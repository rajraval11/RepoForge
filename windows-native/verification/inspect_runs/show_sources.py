"""Print generated sources and final test file of a Gemini run from the evidence store (read-only)."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from local_paths import EVIDENCE  # noqa: E402

ev = EVIDENCE
rid = sys.argv[1]
c = sqlite3.connect(f"file:{ev / 'storage' / 'reproforge.db'}?mode=ro", uri=True)
for path, version, role, content in c.execute(
        "select path, version, role, content from file_versions where run_id=? order by path, version", (rid,)):
    if len(sys.argv) > 2 and sys.argv[2] not in path:
        continue
    print(f"===== {path} v{version} ({role})\n{content[:4000]}\n")
