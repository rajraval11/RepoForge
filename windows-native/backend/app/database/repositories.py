from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import EventRow, FileVersion, Project, Record, Run
from .session import utcnow_iso


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


class ProjectRepo:
    def __init__(self, db: Session):
        self.db = db

    def create(self, name: str, objective: str | None) -> Project:
        now = utcnow_iso()
        p = Project(id=new_id("proj"), name=name, objective=objective, created_at=now, updated_at=now, status="created")
        self.db.add(p)
        self.db.flush()
        return p

    def get(self, pid: str) -> Project | None:
        return self.db.get(Project, pid)

    def list(self) -> list[Project]:
        return list(self.db.scalars(select(Project).order_by(Project.created_at.desc())))

    def touch(self, p: Project, **fields: Any) -> None:
        for k, v in fields.items():
            setattr(p, k, v)
        p.updated_at = utcnow_iso()

    def delete(self, p: Project) -> None:
        run_ids = [r.id for r in self.db.scalars(select(Run).where(Run.project_id == p.id))]
        for rid in run_ids:
            for model in (Record, EventRow, FileVersion):
                self.db.execute(delete(model).where(model.run_id == rid))
        self.db.execute(delete(Run).where(Run.project_id == p.id))
        self.db.delete(p)


class RunRepo:
    def __init__(self, db: Session):
        self.db = db

    def create(self, project_id: str, config: dict) -> Run:
        now = utcnow_iso()
        r = Run(id=new_id("run"), project_id=project_id, status="queued", config=config,
                usage={"tokens": 0, "llm_calls": 0, "repair_iterations": 0, "experiments_run": 0, "elapsed_seconds": 0.0},
                created_at=now, updated_at=now)
        self.db.add(r)
        self.db.flush()
        return r

    def get(self, rid: str) -> Run | None:
        return self.db.get(Run, rid)

    def for_project(self, pid: str) -> list[Run]:
        return list(self.db.scalars(select(Run).where(Run.project_id == pid).order_by(Run.created_at.desc())))

    def update(self, r: Run, **fields: Any) -> Run:
        for k, v in fields.items():
            setattr(r, k, v)
        r.updated_at = utcnow_iso()
        return r


class RecordRepo:
    def __init__(self, db: Session):
        self.db = db

    def put(self, run_id: str, kind: str, key: str, data: dict) -> None:
        row = self.db.scalar(select(Record).where(Record.run_id == run_id, Record.kind == kind, Record.key == key))
        now = utcnow_iso()
        if row:
            row.data, row.updated_at = data, now
        else:
            self.db.add(Record(run_id=run_id, kind=kind, key=key, data=data, created_at=now, updated_at=now))
        self.db.flush()

    def get(self, run_id: str, kind: str, key: str) -> dict | None:
        row = self.db.scalar(select(Record).where(Record.run_id == run_id, Record.kind == kind, Record.key == key))
        return row.data if row else None

    def list(self, run_id: str, kind: str) -> list[dict]:
        rows = self.db.scalars(select(Record).where(Record.run_id == run_id, Record.kind == kind).order_by(Record.pk))
        return [r.data for r in rows]

    def clear(self, run_id: str, kind: str) -> None:
        self.db.execute(delete(Record).where(Record.run_id == run_id, Record.kind == kind))


class EventRepo:
    def __init__(self, db: Session):
        self.db = db

    def add(self, run_id: str, type_: str, stage: str | None, message: str, payload: dict | None) -> EventRow:
        row = EventRow(id=new_id("evt"), run_id=run_id, type=type_, stage=stage, message=message[:2000],
                       timestamp=utcnow_iso(), payload=payload or {})
        self.db.add(row)
        self.db.flush()
        return row

    def after(self, run_id: str, seq: int, limit: int = 200) -> list[EventRow]:
        return list(self.db.scalars(select(EventRow).where(EventRow.run_id == run_id, EventRow.seq > seq)
                                    .order_by(EventRow.seq).limit(limit)))

    def seq_of(self, run_id: str, event_id: str) -> int | None:
        row = self.db.scalar(select(EventRow).where(EventRow.run_id == run_id, EventRow.id == event_id))
        return row.seq if row else None
