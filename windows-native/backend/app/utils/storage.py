from __future__ import annotations

from pathlib import Path

from ..config import get_settings


def project_dir(project_id: str) -> Path:
    d = get_settings().storage_dir / "projects" / project_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def paper_path(project_id: str) -> Path:
    return project_dir(project_id) / "paper.pdf"


def dataset_dir(project_id: str) -> Path:
    d = project_dir(project_id) / "dataset"
    d.mkdir(parents=True, exist_ok=True)
    return d
