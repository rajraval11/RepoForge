"""Read-only look at the native SQLite database (no writes; opened with mode=ro)."""
import sqlite3
from pathlib import Path

p = Path(__file__).resolve().parents[1] / "backend" / "storage" / "reproforge.db"
print("exists", p.exists())
if p.exists():
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    print("alembic version", c.execute("select version_num from alembic_version").fetchall())
    print("run status counts", c.execute("select status, count(*) from runs group by status").fetchall())
    print("projects with >1 active run", c.execute(
        "select project_id, count(*) from runs where status in ('queued','running') group by project_id having count(*) > 1").fetchall())
    print("indexes on runs", c.execute("select name, sql from sqlite_master where type='index' and tbl_name='runs'").fetchall())
    print("projects", c.execute("select count(*) from projects").fetchall())
