from __future__ import annotations

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database.session import Base


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    objective: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(40))
    updated_at: Mapped[str] = mapped_column(String(40))
    paper_filename: Mapped[str | None] = mapped_column(String(200), nullable=True)
    paper_pages: Mapped[int | None] = mapped_column(Integer, nullable=True)
    paper_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dataset_filename: Mapped[str | None] = mapped_column(String(200), nullable=True)
    latest_run_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="created")
