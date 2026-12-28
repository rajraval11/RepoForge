# ReproForge AI on Windows

**Double-click [Start-ReproForge.cmd](Start-ReproForge.cmd)** in this folder. Keep its window open. Once Uvicorn starts, open [API docs](http://localhost:8000/docs) or [health](http://localhost:8000/api/v1/health). Stop the server with Ctrl+C. Stop any previous listener on port 8000 first.

The API and Python workflow run directly on Windows. No Ubuntu terminal, administrator permission or change to Smart App Control is required. The default is the scripted offline provider with no Gemini key. Docker Desktop is still required to execute generated Python. Open Docker Desktop normally and check `sandbox.available` in health. If Docker is unavailable the workflow stops safely. It never runs generated code on Windows.

## Where Python packages and data live

The launcher uses, in this order: a dedicated `windows-native/.venv`, then 64-bit Windows Python 3.13 via `py -3.13` or `python`. It verifies the 73 pinned packages from `backend/requirements.windows.lock.txt` and rejects the retired workflow packages (LangGraph, LangSmith, meteorjson). No second backend or other project is needed.

- **Fresh checkout (any PC):** leave `.local-home` absent. Packages come from `.venv` (see Clean installation below), data from `backend/storage` (SQLite, uploads, cached responses, ZIPs) and settings from `windows-native/.env` (optional). All three are git-ignored. Never commit them.
- **Original development PC only:** `windows-native/.local-home` is a one-line pointer to a private directory that holds the isolated packages, the settings file, the active storage and historical evidence. It is git-ignored and must not be copied to other PCs.
## Check readiness

From PowerShell in `windows-native` use the following commands with the server stopped.

```powershell
.\Start-ReproForge.cmd --check
.\Start-ReproForge.cmd --smoke
.\Start-ReproForge.cmd --test
```

`--check` checks the dependency set and imports. `--smoke` starts a temporary HTTP server, uploads the held-out LayerNorm PDF, checks a deliberately unsupported offline run and exits. A partial result is correct for this probe. `--test` runs the entire offline pytest suite. Its Docker tests run only when the daemon and image are available. Read the skip count.

The root `Start-ReproForge.cmd` offers to build the image when it is missing. To build it by hand, run this from `windows-native` with Docker Desktop running and its Linux engine accessible.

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

The frontend origin remains `http://localhost:5173`. See [API documentation](../docs/API_DOCUMENTATION.md) and [frontend integration](../docs/FRONTEND_INTEGRATION.md) for the original shared contract. The historical WSL guide is archived with the old source.

## Optional Gemini mode

No Gemini request was sent during migration. Use only after independently verifying the key belongs to a free-tier project with quota available. The flag confirms this decision locally. It cannot query billing status. No paid billing is enabled by the launcher.

```powershell
$env:RF_FREE_TIER_CONFIRMED = "1"
.\Start-ReproForge.cmd --gemini
```

This mode reads only `GEMINI_API_KEY` and `GEMINI_MODEL` settings from `.env` in the configured data directory (or the launcher folder on a fresh installation) into the process when needed. Existing process values take priority. Do not paste a key into a command, frontend or report. Stop new submissions at the first quota signal. To return to offline mode, restart without flags.

## Clean installation on another PC

With standard Windows Python 3.13 x64, run these commands from this folder. This route requires package-index access and an empty dedicated environment. None of the old dependency folders are needed.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --no-deps -r backend\requirements.windows.lock.txt
.\.venv\Scripts\python.exe -m pip check
.\Start-ReproForge.cmd --smoke
```

The Windows lock contains the full audited dependency closure. The shorter files in `backend` specify the direct dependencies. If installation fails, obtain the missing approved wheels. Do not disable security controls or loosen dependency pins.

See [migration and verification results](../docs/history/MIGRATION_REPORT.md).
