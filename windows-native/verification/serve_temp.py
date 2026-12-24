"""Serve the real native app on 127.0.0.1:8000 with the launcher's offline environment but a caller-chosen storage dir.

    set RF_VERIFY_STORAGE=C:\\...\\tmpdir & py -3.13 -I -S -B verification\\serve_temp.py
Used by live_checks.py so live verification never writes to backend/storage.
"""
import hashlib
import os
import site
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
key = hashlib.sha256((BACKEND / "requirements.windows.lock.txt").read_bytes()).hexdigest()[:16]
site.addsitedir(str(Path(os.environ["LOCALAPPDATA"]) / "ReproForge" / "native-packages" / key))
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
os.environ.update(STORAGE_DIR=os.environ["RF_VERIFY_STORAGE"], DATABASE_URL="", LLM_PROVIDER="offline", GEMINI_API_KEY="",
                  OFFLINE_FAULT_INJECTION=os.environ.get("RF_VERIFY_FAULT", "false"))
import uvicorn  # noqa: E402

from app.main import app  # noqa: E402

uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("RF_VERIFY_PORT", "8000")), workers=1, loop="asyncio",
            http="h11", log_level="warning")
