# ReproForge AI on Windows

**Double-click [Start-ReproForge.cmd](Start-ReproForge.cmd)** in this folder. Keep its window open. Once Uvicorn starts, open [API docs](http://localhost:8000/docs) or [health](http://localhost:8000/api/v1/health). Stop the server with Ctrl+C. Stop any previous listener on port 8000 first.

The API and Python workflow run directly on Windows. No Ubuntu terminal, administrator permission or change to Smart App Control is required. The default is the scripted offline provider with no Gemini key. Docker Desktop is still required to execute generated Python. Open Docker Desktop normally and check `sandbox.available` in health. If Docker is unavailable the workflow stops safely. It never runs generated code on Windows.

## First launch on this computer

The launcher prefers a dedicated `windows-native/.venv`, then 64-bit Windows Python 3.13 via `py` or `python`. This PC also has a CPython 3.13 distribution included with MySQL Workbench. The launcher can use that interpreter in isolation if both standard commands are unavailable. It uses no MySQL services and makes no changes to the Workbench installation.

Without a dedicated virtual environment, the first launch builds a private dependency directory in `%LOCALAPPDATA%\ReproForge\native-packages`. Allow time for the initial copy. It takes only the 73 locked packages from the original sibling installation, verifies hashed files against their installed RECORD entries and omits external scripts and bytecode. It never adds the old environment to Python's search path. The local hashes detect changes against the installation, without proving upstream authenticity. The launcher checks all 73 versions and refuses to start if it can import the removed workflow packages. No package download is required for this route.

Keep the sibling `../backend` folder for the package source, optional settings, original evidence and compressed rollback copy. The new server uses `windows-native/backend/storage` for a separate SQLite database, generated files and cache. It does not copy the original environment file or alter original results. Old LangGraph checkpoints remain in the original folder. They cannot be resumed by the native engine. Start a new job in this copy.

## Check readiness

From PowerShell in `windows-native` use the following commands with the server stopped.

```powershell
.\Start-ReproForge.cmd --check
.\Start-ReproForge.cmd --smoke
.\Start-ReproForge.cmd --test
```

`--check` checks the dependency set and imports. `--smoke` starts a temporary HTTP server, uploads the held-out LayerNorm PDF, checks a deliberately unsupported offline run and exits. A partial result is correct for this probe. `--test` runs the entire offline pytest suite. Its Docker tests run only when the daemon and image are available. Read the skip count.

To build the standard image when missing, run this from `windows-native` with Docker Desktop running and its Linux engine accessible.

```powershell
docker version
docker build -t reproforge-sandbox:latest .\backend\sandbox
```

The Dockerfile and execution policy are unchanged. Building may download image layers and packages. Do not run any extracted research code directly.

## First demo

1. Start the server and check that `orchestration_available` and `sandbox.available` are both true. The status field alone only confirms that the API is responding.
2. Open [Swagger UI](http://localhost:8000/docs). POST `/api/v1/projects` with `{"name":"Adam demo"}`. Copy the returned ID.
3. POST `/api/v1/projects/{project_id}/paper` using `backend/benchmarks/papers/adam.pdf` as the multipart file.
4. POST `/api/v1/projects/{project_id}/runs` with `{"max_experiments":1}`. Follow the run ID through `/api/v1/runs/{run_id}`, `/events`, `/report?format=html` and `/download`.

The frontend origin remains `http://localhost:5173`. See [API documentation](../API_DOCUMENTATION.md) and [frontend integration](../FRONTEND_INTEGRATION.md) for the original shared contract. The historical WSL guide is archived with the old source.

## Optional Gemini mode

No Gemini request was sent during migration. Use only after independently verifying the key belongs to a free-tier project with quota available. The flag confirms this decision locally. It cannot query billing status. No paid billing is enabled by the launcher.

```powershell
$env:RF_FREE_TIER_CONFIRMED = "1"
.\Start-ReproForge.cmd --gemini
```

This mode reads only `GEMINI_API_KEY` and `GEMINI_MODEL` settings from the original `../backend/.env` into the process when needed. Existing process values take priority. Do not paste a key into a command, frontend or report. Stop new submissions at the first quota signal. To return to offline mode, restart without flags.

## Clean installation on another PC

With standard Windows Python 3.13 x64, run these commands from this folder. This route requires package-index access and an empty dedicated environment. None of the old dependency folders are needed.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --no-deps -r backend\requirements.windows.lock.txt
.\.venv\Scripts\python.exe -m pip check
.\Start-ReproForge.cmd --smoke
```

The Windows lock contains the full audited dependency closure. The shorter files in `backend` specify the direct dependencies. If installation fails, obtain the missing approved wheels or use the original local installation. Do not disable security controls or loosen dependency pins.

See [migration and verification results](MIGRATION_REPORT.md).
