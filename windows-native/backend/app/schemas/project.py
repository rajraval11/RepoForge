from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    objective: str | None = Field(default=None, max_length=4000)

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must contain at least one non-whitespace character")
        return v

    @field_validator("objective")
    @classmethod
    def _blank_objective_is_none(cls, v: str | None) -> str | None:
        return (v.strip() or None) if v is not None else None


class Project(BaseModel):
    id: str
    name: str
    objective: str | None
    created_at: str
    updated_at: str
    paper_filename: str | None
    latest_run_id: str | None
    status: str
