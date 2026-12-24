"""Content-addressed cache for structured LLM responses (saves free-tier quota and makes reruns reproducible).

Key = sha256(provider, model, task, schema, system prompt, prompt, image hashes). Editing a prompt, changing the model or
changing the input therefore invalidates the entry automatically. Only successful, schema-valid responses are stored.
Contains no secrets (keys are never part of prompts or responses).
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from ..config import get_settings


def _dir() -> Path:
    d = get_settings().storage_dir / "cache" / "llm"
    d.mkdir(parents=True, exist_ok=True)
    return d


def make_key(provider: str, model: str | None, task: str, schema: str, system: str, prompt: str, images: list[bytes] | None) -> str:
    h = hashlib.sha256()
    for part in (provider, model or "", task, schema, system, prompt):
        h.update(part.encode("utf-8"))
        h.update(b"\x00")
    for img in images or []:
        h.update(hashlib.sha256(img).digest())
    return h.hexdigest()


def get(key: str) -> dict | None:
    p = _dir() / f"{key}.json"
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("output"), str):
            return None
        if not all(isinstance(data.get(field), int) and data[field] >= 0 for field in ("prompt_tokens", "output_tokens")):
            return None
        return data
    except (OSError, ValueError):
        return None


def put(key: str, output_json: str, prompt_tokens: int, output_tokens: int, task: str) -> None:
    p = _dir() / f"{key}.json"
    # Concurrent worker threads may generate the same answer. Publish only complete files.
    with tempfile.NamedTemporaryFile(dir=p.parent, delete=False, mode="w", encoding="utf-8") as stream:
        tmp = Path(stream.name)
        json.dump({"task": task, "output": output_json, "prompt_tokens": prompt_tokens,
                   "output_tokens": output_tokens}, stream)
    try:
        tmp.replace(p)
    finally:
        tmp.unlink(missing_ok=True)
