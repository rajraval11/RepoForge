"""Verify Alembic migrations on a brand-new temporary SQLite database."""
import os
import sqlite3
import tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp(prefix="rf-mig-"))
os.environ["STORAGE_DIR"] = str(tmp)
os.environ["DATABASE_URL"] = ""  # never downgrade a configured application database

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from alembic.runtime.migration import MigrationContext  # noqa: E402
from alembic.autogenerate import compare_metadata  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402

from app.config import BACKEND_DIR, get_settings  # noqa: E402
from app.database.session import Base, init_db  # noqa: E402
from app import models  # noqa: E402,F401

db = tmp / "reproforge.db"
init_db()  # upgrade head via the same code path the API uses at startup
tables = {r[0] for r in sqlite3.connect(db).execute("select name from sqlite_master where type='table'")}
print("tables after upgrade:", sorted(tables))
assert {"projects", "runs", "records", "events", "file_versions", "alembic_version"} <= tables

eng = create_engine(get_settings().db_url)
with eng.connect() as c:
    diff = compare_metadata(MigrationContext.configure(c), Base.metadata)
print("schema drift vs models:", diff or "none")
assert not diff

cfg = Config(str(BACKEND_DIR / "alembic.ini"))
cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
cfg.set_main_option("sqlalchemy.url", get_settings().db_url)
command.downgrade(cfg, "base")
left = {r[0] for r in sqlite3.connect(db).execute("select name from sqlite_master where type='table'")} - {"alembic_version"}
print("tables after downgrade:", sorted(left))
assert not left
command.upgrade(cfg, "head")
print("re-upgrade OK; MIGRATIONS VERIFIED on", db)
