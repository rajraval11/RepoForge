"""Append-only version history for every generated file, plus the frozen-test ledger."""
from __future__ import annotations

import hashlib
from pathlib import Path

from sqlalchemy import select

from ..config import get_settings
from ..database.repositories import RecordRepo
from ..database.session import session_scope, utcnow_iso
from ..models import FileVersion
from ..security.path_validation import normalize_relative_path, safe_join


class FrozenTestViolation(Exception):
    pass


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_dir(run_id: str) -> Path:
    d = get_settings().storage_dir / "runs" / run_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def workspace_dir(run_id: str) -> Path:
    d = run_dir(run_id) / "workspace"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _latest_row(db, run_id: str, path: str) -> FileVersion | None:
    return db.scalar(select(FileVersion).where(FileVersion.run_id == run_id, FileVersion.path == path)
                     .order_by(FileVersion.version.desc()).limit(1))


def save_file(run_id: str, path: str, content: str, *, role: str, author: str, reason: str,
              frozen: bool = False, _amend: bool = False) -> dict:
    """Store a new version (no-op if content is unchanged). Frozen tests can only change via `amend_test`."""
    path = normalize_relative_path(path)
    if len(content.encode("utf-8")) > 512 * 1024:
        raise ValueError(f"generated file too large: {path}")
    with session_scope() as db:
        cur = _latest_row(db, run_id, path)
        if cur and cur.frozen and not _amend:
            raise FrozenTestViolation(f"{path} is frozen; use amend_test() with a justification")
        if cur and cur.sha256 == sha(content):
            return {"path": path, "version": cur.version, "sha256": cur.sha256, "changed": False}
        row = FileVersion(run_id=run_id, path=path, version=(cur.version + 1) if cur else 1, role=role,
                          content=content, sha256=sha(content), author=author, reason=reason[:1000],
                          frozen=frozen or bool(cur and cur.frozen), created_at=utcnow_iso())
        db.add(row)
        db.flush()
        out = {"path": path, "version": row.version, "sha256": row.sha256, "changed": True}
    target = safe_join(workspace_dir(run_id), path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return out


def amend_test(run_id: str, path: str, content: str, *, justification: str, author: str) -> dict:
    """The only sanctioned way to change a frozen test. Recorded and surfaced in the report."""
    if not justification or len(justification.strip()) < 20:
        raise ValueError("a substantive justification is required to amend a frozen test")
    with session_scope() as db:
        old = _latest_row(db, run_id, path)
        if not old or old.role != "test" or not old.frozen:
            raise ValueError("expected a registered frozen test file")
        old_sha, old_v = old.sha256, old.version
    info = save_file(run_id, path, content, role="test", author=author, reason=f"AMENDMENT: {justification}",
                     frozen=True, _amend=True)
    if info["changed"]:
        with session_scope() as db:
            RecordRepo(db).put(run_id, "test_amendment", f"{path}@v{info['version']}", {
                "path": path, "from_version": old_v, "to_version": info["version"], "old_sha256": old_sha,
                "new_sha256": info["sha256"], "justification": justification, "author": author, "timestamp": utcnow_iso()})
    return info


def latest_files(run_id: str) -> dict[str, FileVersion]:
    with session_scope() as db:
        rows = db.scalars(select(FileVersion).where(FileVersion.run_id == run_id)
                          .order_by(FileVersion.path, FileVersion.version))
        latest: dict[str, FileVersion] = {}
        for r in rows:
            latest[r.path] = r
        return latest


def all_versions(run_id: str) -> list[dict]:
    with session_scope() as db:
        rows = db.scalars(select(FileVersion).where(FileVersion.run_id == run_id)
                          .order_by(FileVersion.path, FileVersion.version))
        return [{"path": r.path, "version": r.version, "role": r.role, "sha256": r.sha256, "author": r.author,
                 "reason": r.reason, "frozen": r.frozen, "created_at": r.created_at, "size_bytes": len(r.content.encode())}
                for r in rows]


def get_content(run_id: str, path: str, version: int | None = None) -> str | None:
    path = normalize_relative_path(path)
    with session_scope() as db:
        q = select(FileVersion).where(FileVersion.run_id == run_id, FileVersion.path == path)
        q = q.where(FileVersion.version == version) if version else q.order_by(FileVersion.version.desc()).limit(1)
        row = db.scalar(q)
        return row.content if row else None


def sandbox_payload(run_id: str, roles: set[str] | None = None) -> dict[str, bytes]:
    return {p: v.content.encode("utf-8") for p, v in latest_files(run_id).items() if not roles or v.role in roles}


def frozen_test_report(run_id: str) -> dict:
    """Compare current test files with their first frozen version; list unrecorded drift (should be empty)."""
    with session_scope() as db:
        rows = list(db.scalars(select(FileVersion).where(FileVersion.run_id == run_id, FileVersion.role == "test")
                               .order_by(FileVersion.path, FileVersion.version)))
        amendments = RecordRepo(db).list(run_id, "test_amendment")
    by_path: dict[str, list[FileVersion]] = {}
    for r in rows:
        by_path.setdefault(r.path, []).append(r)
    recorded = {(a["path"], a["to_version"]) for a in amendments}
    unrecorded = [{"path": p, "version": v.version} for p, vs in by_path.items() for v in vs[1:]
                  if (p, v.version) not in recorded]
    return {"frozen_files": {p: vs[0].sha256 for p, vs in by_path.items()}, "amendments": amendments,
            "unrecorded_changes": unrecorded}
