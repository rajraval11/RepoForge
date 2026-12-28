"""Read-only: latest content of one file of a run (evidence store first, then launcher store). Optional filter on a function name."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from local_paths import EVIDENCE, STORAGE  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
rid, path = sys.argv[1], sys.argv[2]
fn = sys.argv[3] if len(sys.argv) > 3 else None
for db in (EVIDENCE / "storage/reproforge.db", STORAGE / "reproforge.db"):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    row = c.execute("select version, content from file_versions where run_id=? and path=? order by version desc limit 1",
                    (rid, path)).fetchone()
    if row:
        body = row[1]
        if fn:
            lines = body.splitlines()
            start = next(i for i, l in enumerate(lines) if f"def {fn}(" in l)
            while start > 0 and lines[start - 1].lstrip().startswith("@"):
                start -= 1
            end = next((j for j in range(start + 1, len(lines)) if lines[j].startswith(("def ", "@", "class "))
                        and f"def {fn}(" not in lines[j]), len(lines))
            body = "\n".join(lines[start:end])
        print(f"--- {path} v{row[0]}\n{body}")
        break
