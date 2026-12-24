from __future__ import annotations

import json
import os
import shutil
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"

DEV_PAPERS = ["adam", "focal_loss", "attention"]
HELDOUT_PAPERS = ["layernorm_heldout"]


def setup_isolated_storage(prefix: str = "rf-bench-") -> Path:
    """Must run before importing `app` so benchmark runs never touch real project data."""
    d = Path(tempfile.mkdtemp(prefix=prefix))
    os.environ["STORAGE_DIR"] = str(d)
    os.environ["DATABASE_URL"] = ""
    return d


def junit_status(files: dict[str, bytes]) -> list[tuple[str, str]]:
    if "junit.xml" not in files:
        return []
    out = []
    for tc in ET.fromstring(files["junit.xml"]).iter("testcase"):
        st = "passed"
        for ch in tc:
            if ch.tag in ("failure", "error"):
                st = "failed"
            elif ch.tag == "skipped":
                st = "skipped"
        out.append((tc.get("name"), st))
    return out


def ref_tests(algo: str) -> dict[str, bytes]:
    p = HERE / "reference_tests" / algo / "test_reference.py"
    return {"tests/test_reference.py": p.read_bytes()}


def evaluate_with_reference(sandbox, algo: str, sources: dict[str, str]) -> dict:
    """Run the benchmark's reference tests against an implementation. Returns executable flag and pass counts."""
    files = {p: c.encode() for p, c in sources.items()}
    files.update(ref_tests(algo))
    r = sandbox.execute(files, "pytest", {"paths": ["tests"]}, timeout=90)
    res = junit_status(r.files)
    total = len(res)
    passed = sum(s == "passed" for _, s in res)
    executable = any(n == "test_importable_and_callable" and s == "passed" for n, s in res) or any(
        n in ("test_executable",) and s == "passed" for n, s in res)
    return {"executable": executable, "passed": passed, "total": total, "pass_rate": (passed / total) if total else 0.0,
            "failed_tests": [n for n, s in res if s == "failed"], "timed_out": r.timed_out}


def save_json(name: str, obj) -> Path:
    RESULTS.mkdir(exist_ok=True)
    p = RESULTS / name
    p.write_text(json.dumps(obj, indent=2, default=str), encoding="utf-8")
    return p
