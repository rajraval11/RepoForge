"""Run a backend script with the launcher's isolated, offline environment and a TEMPORARY storage directory.

    py -3.13 -I -S -B verification\\run_script.py scripts\\verify_migrations.py [args...]
"""
import hashlib
import os
import runpy
import site
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
key = hashlib.sha256((BACKEND / "requirements.windows.lock.txt").read_bytes()).hexdigest()[:16]
site.addsitedir(str(Path(os.environ["LOCALAPPDATA"]) / "ReproForge" / "native-packages" / key))
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("STORAGE_DIR", tempfile.mkdtemp(prefix="rf-verify-"))
os.environ.update(DATABASE_URL="", LLM_PROVIDER="offline", OFFLINE_FAULT_INJECTION="false", GEMINI_API_KEY="")
script = sys.argv.pop(1)
runpy.run_path(str((BACKEND / script) if not Path(script).is_absolute() else script), run_name="__main__")
