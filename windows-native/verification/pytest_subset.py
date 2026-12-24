"""Run a pytest subset with exactly the launcher's isolated environment (offline, no Gemini key).

    py -3.13 -I -S -B verification\\pytest_subset.py tests/unit -q
Uses the staged audited package set that run_windows.py prepares; it never adds the original site-packages.
"""
import hashlib
import os
import site
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
key = hashlib.sha256((BACKEND / "requirements.windows.lock.txt").read_bytes()).hexdigest()[:16]
pkgs = Path(os.environ["LOCALAPPDATA"]) / "ReproForge" / "native-packages" / key
if not pkgs.is_dir():
    raise SystemExit(f"Staged packages not found at {pkgs}; run Start-ReproForge.cmd --check once first.")
site.addsitedir(str(pkgs))
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
os.environ.update(STORAGE_DIR=str(BACKEND / "storage"), DATABASE_URL="", LLM_PROVIDER="offline",
                  OFFLINE_FAULT_INJECTION="false", GEMINI_API_KEY="", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
import pytest  # noqa: E402

raise SystemExit(pytest.main(sys.argv[1:] or ["-rs", "--tb=short"]))
