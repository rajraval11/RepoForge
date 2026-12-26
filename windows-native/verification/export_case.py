"""Read-only: export every file version and the test records of one historical run to a UTF-8 JSON file (for regression
fixtures). Searches the private evidence store first, then the launcher store.
    py -3.13 -I -S -B verification\\export_case.py <run_id> <out.json>
"""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import EVIDENCE, STORAGE  # noqa: E402

rid, out = sys.argv[1], Path(sys.argv[2])
for db in (EVIDENCE / "storage/reproforge.db", STORAGE / "reproforge.db"):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    files = c.execute("select path, version, author, reason, content from file_versions where run_id=? order by pk",
                      (rid,)).fetchall()
    if not files:
        continue
    rec = lambda k: [json.loads(d) for (d,) in c.execute(  # noqa: E731
        "select data from records where run_id=? and kind=? order by pk", (rid, k))]
    out.write_text(json.dumps({"run_id": rid, "files": [dict(zip(("path", "version", "author", "reason", "content"), f))
                                                        for f in files],
                               "tests": rec("test"), "test_runs": rec("test_run"), "diagnoses": rec("diagnosis"),
                               "repairs": rec("repair"), "reviews": rec("test_review"), "experiments": rec("experiment")},
                              indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"exported {len(files)} file versions")
    break
