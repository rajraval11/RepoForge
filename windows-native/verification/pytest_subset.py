"""Run a pytest subset with exactly the launcher's isolated environment (offline, no Gemini key).

    py -3.13 -I -S -B verification\\pytest_subset.py tests/unit -q
Uses the same dependencies as the Windows launcher.
"""
import os
import site
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import PACKAGES, STORAGE, VENV_PACKAGES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
pkgs = VENV_PACKAGES if VENV_PACKAGES.is_dir() else PACKAGES
if not pkgs.is_dir():
    raise SystemExit(f"Packages not found at {pkgs}. See the Windows installation instructions.")
site.addsitedir(str(pkgs))
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
os.environ.update(STORAGE_DIR=str(STORAGE), DATABASE_URL="", LLM_PROVIDER="offline",
                  OFFLINE_FAULT_INJECTION="false", GEMINI_API_KEY="", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
import pytest  # noqa: E402

raise SystemExit(pytest.main(sys.argv[1:] or ["-rs", "--tb=short"]))
