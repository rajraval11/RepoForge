# ReproForge AI · React frontend

This folder contains the integrated version of the teammate's React interface. It connects to the existing native FastAPI service over localhost. There is no Express server, model SDK, or secret in the web app.

## Start on Windows

The simplest way is the root launcher, `.\Start-ReproForge.cmd`, which starts backend and frontend together (offline mode) and opens the browser. The manual steps follow.

On the original machine the frontend dependencies are already installed. On another machine, use Node.js 24 and npm. From this folder run the following once.

```powershell
npm.cmd ci --ignore-scripts
```

The backend is a separate project. Use the native backend README for its Python 3.13 installation. Open Docker Desktop and wait for the Linux engine to start. If its image is missing, use this command from the hackathon project root.

```powershell
docker build -t reproforge-sandbox:latest .\windows-native\backend\sandbox
```

Start these in **two separate PowerShell windows** from the project root. You can also double-click each launcher.

```powershell
.\windows-native\Start-ReproForge.cmd
```

```powershell
.\frontend\Start-Frontend.cmd
```

The frontend launcher runs `npm.cmd run dev` in this folder. Open [Projects](http://localhost:5173) and check the provider and Docker status. Use Ctrl+C in each terminal to stop the services.

- [Health](http://localhost:8000/api/v1/health) should show `orchestration_available` and `sandbox.available` as true before starting work. [FastAPI docs](http://localhost:8000/docs) lists the routes.
- Local development connects to FastAPI on port 8000 automatically. Keep the UI on port 5173 for CORS.
- Production builds use `/api/v1` on the same domain as the website. Route that path and its subpaths to FastAPI, preserving the prefix and streaming events without buffering. A static-only host needs a reverse proxy for the API. Visitors never configure a server.
- The native launcher defaults to a scripted offline provider. It supports a limited set of reference examples. For this workflow use `windows-native/backend/benchmarks/papers/adam.pdf`. The held-out LayerNorm paper can intentionally return partial offline.
- Keep `GEMINI_API_KEY` and `GEMINI_MODEL` on the backend only. No frontend environment file is needed. Never include a key in a ZIP, URL or browser setting. The app asks before starting a Gemini run. Only use a confirmed free-tier backend if choosing that mode.
- Docker is required for execution. If it is unavailable, **Start Run** and **Resume** are disabled. Existing projects and local examples can still be viewed.

## Workflow

1. Select a PDF up to 25 MiB. Under **Advanced Settings**, optionally attach CSV, JSON, NPY or NPZ up to 4 MiB and set the objective and time budget.
2. **Start Run** creates a project, uploads the files and starts a run. Defaults are 600 seconds, 50,000 tokens, 3 repair iterations and 5 experiments. An upload rejected by FastAPI can leave a project with no runs.
3. **Paper & Code** shows project text, claims and file revisions. The original PDF reflects the current project upload. Structured equations appear only when the extraction belongs to the selected run.
4. Follow the event stream under **Activity**. Open **Saved projects** to revisit a run and replay events. Cancel active work or resume a failed or cancelled run if the backend has a usable checkpoint.
5. **Visual Explorer** follows actual graph links and displays measured parameter sweeps. **Validation Lab** lists tests, experiments and assumptions. The displayed pass rate uses passed and failed assertions only. Check skipped and errored rows separately.
6. **Results & Reports** shows backend verdicts and limitations. Download the HTML report or ZIP when available. Treat generated code as untrusted and keep execution inside the restricted sandbox.

The three interactive examples are separate illustrations. Their trajectories, code and test rows are prewritten. They cannot produce backend reports or ZIPs. The optional 3D view requires WebGL 2.

## Verification

From this folder:

```powershell
npm.cmd test            # 23 unit tests: API client, SSE cursor handling, status colours, routing, code highlighting and diff
npm.cmd run build       # TypeScript check + production build
npm.cmd run e2e         # browser journey, needs both servers running (see below)
npm.cmd run e2e:saved   # opens every saved run on all four screens; read-only
```

`npm run e2e` drives the installed Microsoft Edge or Google Chrome through `playwright-core` (no browser download) against a **real backend with real Docker**. It performs the whole journey (18 steps): connection check, PDF upload, objective and budget, live run, activity stream, extraction, claims, source and versions, claim graph, tests, experiments, assumptions, report, HTML report, ZIP download and integrity check, refresh, reopen, switching screens during a run without reconnecting, cancel and resume, illustrative examples, phone and tablet layouts, long file names, and network loss with recovery. `E2E_ONLY=<regex>` runs a subset. It fails on any console error, page error or failed API call. Use a throwaway backend so test projects stay out of your real data:

```powershell
# terminal 1 (repository root): temporary storage, offline provider, port 8000
$env:RF_VERIFY_STORAGE = Join-Path $env:TEMP 'rf-e2e'; New-Item -ItemType Directory -Force $env:RF_VERIFY_STORAGE | Out-Null
py -3.13 -I -S -B .\windows-native\verification\serve_temp.py
# terminal 2
cd frontend; npm.cmd run dev
# terminal 3
cd frontend; npm.cmd run e2e
```

`E2E_API`, `E2E_URL`, `E2E_PAPER`, `E2E_OUT` and `E2E_BROWSER=chrome` override the defaults. Screenshots are written to the temp folder.

`node --experimental-strip-types verify-saved-runs.mjs` is a server-side render check of the four evidence screens for the latest saved run of up to ten projects.

A clean install from the lockfile (`npm ci --ignore-scripts`) passed with 0 reported vulnerabilities. The lazy-loaded 3D example bundle triggers a Vite chunk-size warning (about 620 kB); real runs do not load it.