"""Start the native backend offline. Use a dedicated venv or the audited local package set."""
import argparse
import importlib.metadata as metadata
import importlib.util
import os
from pathlib import Path
import site
import sys

# Isolated Python (-I) excludes the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from local_paths import BACKEND, LOCK, PACKAGES, SETTINGS, STORAGE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gemini", action="store_true", help="Only for a confirmed free-tier project")
    parser.add_argument("--check", action="store_true", help="Offline import and dependency checks only")
    parser.add_argument("--smoke", action="store_true", help="Check native HTTP with a temporary offline database")
    parser.add_argument("--test", action="store_true", help="Run the full offline pytest suite and exit")
    args = parser.parse_args()
    if Path(sys.executable).parent.name == "Python3.13":
        # Some standalone CPython bundles place their standard-library DLLs outside Lib.
        dlls = Path(sys.executable).parents[2] / "bin"
        if dlls.is_dir():
            dll_handle = os.add_dll_directory(str(dlls))
    if sys.platform != "win32" or sys.version_info[:2] != (3, 13) or sys.maxsize <= 2**32:
        raise SystemExit("Use 64-bit Windows Python 3.13.")
    expected = dict(line.split("==") for line in LOCK.read_text().splitlines() if line.strip())
    if sys.flags.no_site:
        if not PACKAGES.is_dir():
            raise SystemExit("Missing native dependencies. Follow the .venv setup in windows-native/README.md.")
        site.addsitedir(str(PACKAGES))
    for name, version in expected.items():
        if metadata.version(name) != version:
            raise SystemExit(f"Package version mismatch for {name}. See README.md.")
    for name in ("meteorjson", "langgraph", "langgraph_sdk", "langsmith", "langchain_core"):
        if importlib.util.find_spec(name) is not None:
            raise SystemExit(f"Unexpected {name} in the native environment. Use a clean environment.")
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    os.environ.update(STORAGE_DIR=str(STORAGE), DATABASE_URL="", LLM_PROVIDER="offline",
                      OFFLINE_FAULT_INJECTION="false")
    if args.gemini and not (args.check or args.smoke or args.test):
        if os.getenv("RF_FREE_TIER_CONFIRMED") != "1":
            raise SystemExit("Gemini requires a confirmed free-tier account. See README.md.")
        # Read only the selected provider settings. Leave the database and sandbox configuration unchanged.
        from dotenv import dotenv_values
        settings = dotenv_values(SETTINGS, interpolate=False)
        for key in ("GEMINI_API_KEY", "GEMINI_MODEL"):
            if settings.get(key):
                os.environ.setdefault(key, settings[key])
        os.environ["LLM_PROVIDER"] = "gemini"
    else:
        os.environ["GEMINI_API_KEY"] = ""
    if args.test:
        os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        import pytest
        raise SystemExit(pytest.main(["-rs", "--tb=short"]))
    if args.smoke:
        from scripts.windows_smoke import check
        return check()
    from app.main import app
    from app.config import get_settings
    if get_settings().resolved_provider == "gemini" and not get_settings().gemini_api_key:
        raise SystemExit("Missing Gemini key.")
    print(f"Windows Python {sys.version.split()[0]} | {len(expected)} pinned packages | {get_settings().resolved_provider}", flush=True)
    if args.check:
        return
    import uvicorn
    print("API docs: http://localhost:8000/docs", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=8000, workers=1, loop="asyncio", http="h11")


if __name__ == "__main__":
    main()
