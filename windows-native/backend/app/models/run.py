from __future__ import annotations

from sqlalchemy import JSON, Float, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from ..database.session import Base

ACTIVE_STATUSES = ("queued", "running")


class Run(Base):
    __tablename__ = "runs"
    # Database-enforced: a project can have at most one queued/running run (closes the check-then-create race).
    __table_args__ = (Index("uq_runs_one_active_per_project", "project_id", unique=True,
                            sqlite_where=text("status IN ('queued', 'running')")),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    stage: Mapped[str | None] = mapped_column(String(20), nullable=True)
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # budgets, objective
    usage: Mapped[dict] = mapped_column(JSON, default=dict)  # tokens, repairs, experiments, runtime
    provider: Mapped[str | None] = mapped_column(String(20), nullable=True)
    error: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    cancel_requested: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String(40))
    updated_at: Mapped[str] = mapped_column(String(40))
    started_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    finished_at: Mapped[str | None] = mapped_column(String(40), nullable=True)


class Record(Base):
    """Typed JSON evidence rows per run: claim, test, experiment, assumption, extraction, graph, report,
    requirements, mutation, diagnosis, test_amendment."""

    __tablename__ = "records"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)
    key: Mapped[str] = mapped_column(String(80))
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column(String(40))
    updated_at: Mapped[str] = mapped_column(String(40))
