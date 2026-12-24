"""Print generated sources and final test file of a Gemini run from the evidence store (read-only)."""
import json
import sqlite3
import sys
from pathlib import Path

ev = Path(__file__).with_name("gemini-evidence")
rid = sys.argv[1]
c = sqlite3.connect(f"file:{ev / 'storage' / 'reproforge.db'}?mode=ro", uri=True)
for path, version, role, content in c.execute(
        "select path, version, role, content from file_versions where run_id=? order by path, version", (rid,)):
    if len(sys.argv) > 2 and sys.argv[2] not in path:
        continue
    print(f"===== {path} v{version} ({role})\n{content[:4000]}\n")
