"""Local Windows paths used by the launcher and verification utilities."""
import hashlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
LOCK = BACKEND / "requirements.windows.lock.txt"
_pointer = ROOT / ".local-home"
if _pointer.is_file():
    HOME = Path(_pointer.read_text(encoding="utf-8-sig").strip())
    if not HOME.is_absolute() or not HOME.is_dir():
        raise SystemExit("Check windows-native/.local-home. The configured data directory is unavailable.")
    STORAGE = HOME / "storage"
    SETTINGS = HOME / ".env"
    EVIDENCE = HOME / "verification" / "gemini-evidence"
else:
    # A fresh checkout uses its own environment and project-local data.
    HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ReproForge"
    STORAGE = BACKEND / "storage"
    SETTINGS = ROOT / ".env"
    EVIDENCE = ROOT / "verification" / "gemini-evidence"

HISTORICAL_STORAGE = HOME / "history" / "backend" / "storage"
PACKAGES = HOME / "native-packages" / hashlib.sha256(LOCK.read_bytes()).hexdigest()[:16]
VENV_PACKAGES = ROOT / ".venv" / "Lib" / "site-packages"
