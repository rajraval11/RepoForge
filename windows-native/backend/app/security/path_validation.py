"""Path safety for user-supplied and generated paths."""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

ALLOWED_EXT = {".py", ".txt", ".md", ".json", ".cfg", ".toml", ".yaml", ".yml", ".csv", ".html", ".log", ".xml", ".ini",
               ".npy", ".npz"}
_SEG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]*$")


class UnsafePathError(ValueError):
    pass


def normalize_relative_path(path: str, *, allowed_ext: set[str] | None = ALLOWED_EXT, max_len: int = 200) -> str:
    """Validate a POSIX-style relative path and return it normalized. Raises UnsafePathError."""
    if not isinstance(path, str) or not path:
        raise UnsafePathError("empty path")
    if "\x00" in path or "\\" in path:
        raise UnsafePathError("illegal character in path")
    if len(path) > max_len:
        raise UnsafePathError("path too long")
    p = PurePosixPath(path)
    if str(p) != path:  # reject non-canonical forms ("a/./b", "a//b", trailing slash) instead of silently rewriting them
        raise UnsafePathError("path is not in canonical form")
    if p.is_absolute() or re.match(r"^[A-Za-z]:", path):
        raise UnsafePathError("absolute paths are not allowed")
    parts = p.parts
    if not parts or any(seg in ("..", ".") for seg in parts):
        raise UnsafePathError("path traversal is not allowed")
    if any(not _SEG.match(seg) for seg in parts):
        raise UnsafePathError("path contains disallowed characters")
    if allowed_ext is not None and p.suffix.lower() not in allowed_ext:
        raise UnsafePathError(f"file extension {p.suffix!r} not allowed")
    return str(p)


def safe_join(base: Path, rel: str, **kw) -> Path:
    """Join `rel` under `base`, guaranteeing the resolved result stays inside base and is not a symlink escape."""
    rel = normalize_relative_path(rel, **kw)
    base_r = base.resolve()
    target = (base_r / rel).resolve()
    try:
        target.relative_to(base_r)
    except ValueError as e:
        raise UnsafePathError("path escapes base directory") from e
    return target


def sanitize_filename(name: str, default: str = "upload") -> str:
    name = Path(name or "").name
    name = re.sub(r"[^A-Za-z0-9_.\-]", "_", name).lstrip(".")
    return name[:100] or default
