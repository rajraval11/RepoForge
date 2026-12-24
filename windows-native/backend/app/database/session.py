from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from ..config import get_settings


class Base(DeclarativeBase):
    pass


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


_engine = None
_Session = None


def get_engine():
    global _engine, _Session
    if _engine is None:
        s = get_settings()
        _engine = create_engine(s.db_url, connect_args={"check_same_thread": False}, pool_pre_ping=True)

        @event.listens_for(_engine, "connect")
        def _pragma(dbapi_con, _rec):  # WAL allows SSE readers while the orchestrator writes
            cur = dbapi_con.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA busy_timeout=5000")
            cur.close()

        _Session = sessionmaker(bind=_engine, expire_on_commit=False, autoflush=False)
    return _engine


def init_db() -> None:
    """Apply Alembic migrations (the schema's single source of truth) to the configured database."""
    from alembic import command
    from alembic.config import Config

    from .. import models  # noqa: F401  (register tables for autogenerate)
    from ..config import BACKEND_DIR

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", get_settings().db_url.replace("%", "%%"))
    get_engine()
    command.upgrade(cfg, "head")


def reset_engine() -> None:
    """For tests: drop cached engine so a new settings/database URL takes effect."""
    global _engine, _Session
    if _engine is not None:
        _engine.dispose()
    _engine = _Session = None


@contextmanager
def session_scope():
    get_engine()
    db = _Session()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db():
    """FastAPI dependency."""
    get_engine()
    db = _Session()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
