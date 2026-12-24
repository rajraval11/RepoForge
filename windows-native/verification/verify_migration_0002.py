"""Migration 0002 on a temporary database: index SQL, duplicate-active resolution from 0001, downgrade to 0001."""
import os
import sqlite3
import tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp(prefix="rf-mig2-"))
os.environ["STORAGE_DIR"] = str(tmp)
os.environ["DATABASE_URL"] = ""

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

from app.config import BACKEND_DIR, get_settings  # noqa: E402

cfg = Config(str(BACKEND_DIR / "alembic.ini"))
cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
cfg.set_main_option("sqlalchemy.url", get_settings().db_url)
db = tmp / "reproforge.db"

command.upgrade(cfg, "0001")
c = sqlite3.connect(db)
c.execute("insert into projects (id,name,created_at,updated_at,status) values ('p1','p','t','t','created')")
for rid, st, ts in (("r-old", "running", "2026-01-01"), ("r-new", "queued", "2026-01-02"), ("r-done", "completed", "2026-01-03")):
    c.execute("insert into runs (id,project_id,status,progress,config,usage,cancel_requested,created_at,updated_at) "
              "values (?, 'p1', ?, 0, '{}', '{}', 0, ?, ?)", (rid, st, ts, ts))
c.commit()
c.close()
print("seeded 0001 database with two active runs in one project (the old race outcome)")

command.upgrade(cfg, "head")
c = sqlite3.connect(db)
rows = dict(c.execute("select id, status from runs").fetchall())
print("after upgrade:", rows)
assert rows == {"r-old": "failed", "r-new": "queued", "r-done": "completed"}, rows
err = c.execute("select error from runs where id='r-old'").fetchone()[0]
assert "INTERRUPTED" in err, err
sql = c.execute("select sql from sqlite_master where name='uq_runs_one_active_per_project'").fetchone()[0]
print("index:", sql)
assert "UNIQUE" in sql.upper() and "WHERE" in sql.upper() and "queued" in sql and "running" in sql
try:
    c.execute("update runs set status='running' where id='r-old'")
    raise SystemExit("FAIL: database accepted a second active run")
except sqlite3.IntegrityError as e:
    print("second active run rejected by SQLite:", e)
c.execute("update runs set status='cancelled' where id='r-new'")
c.execute("update runs set status='running' where id='r-old'")  # allowed once the other is terminal
c.commit()
c.close()

command.downgrade(cfg, "0001")
c = sqlite3.connect(db)
assert c.execute("select count(*) from sqlite_master where name='uq_runs_one_active_per_project'").fetchone()[0] == 0
assert c.execute("select count(*) from runs").fetchone()[0] == 3  # downgrade removes only the index, never data
c.close()
command.upgrade(cfg, "head")
print("MIGRATION 0002 VERIFIED on", db)
