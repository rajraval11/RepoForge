# ReproForge AI | PS15 Autonomous Research Paper-to-Code

ReproForge reads a research paper, extracts its source-grounded claims and equations, writes **independent tests before any code exists**, generates a Python implementation, executes everything inside a locked-down Docker sandbox, diagnoses and repairs failures, runs experiments on the details the paper leaves open, and issues an evidence-based verdict for every claim. The result is an HTML report and a reproducible ZIP package.

Scope: a CPU-friendly **component** of a paper (for example an optimizer update or a loss). It does not reproduce a paper's full training results, and every report says so.

## Demo for judges

Open [the recorded evidence](docs/DEMO_EVIDENCE.html) in a browser. The page works locally without a launcher, API key or Docker. Expand a component to see the paper excerpts and linked tests. The [two-minute script](docs/DEMO_SCRIPT.md) also covers a live walkthrough.

Gemini completed **4 of 5** component reproductions. The fifth passed its generated tests but its experiment failed. On two separate tasks with fixed interfaces, all three methods passed **16/16** hidden checks. ReproForge used **9.2×** the single-prompt tokens. Its demonstrated benefit is a traceable record of claims, tests and repairs. The optional ablation is incomplete.

## Quick start (Windows 11)

Prerequisites: Windows Python 3.13 x64, Node.js 24, Docker Desktop. Then double-click or run from PowerShell:

```powershell
.\Start-ReproForge.cmd
```

The default launch checks prerequisites, starts Docker Desktop if needed, starts the offline backend and frontend in two windows, and opens <http://localhost:5173>. It uses no model quota. `.\Start-ReproForge.cmd --check` only checks. Close both windows to stop.

First time on a new PC: follow [Clean installation](windows-native/README.md#clean-installation-on-another-pc), then run the launcher. It runs `npm ci` and offers to build the sandbox image (`docker build -t reproforge-sandbox:latest windows-native\backend\sandbox`) when missing.

Open the app, upload `windows-native/backend/benchmarks/papers/adam.pdf`, press **Start Run** and follow the agents. A run takes about 40 seconds offline.

## Two modes, never mixed up

| Mode | What generates code and tests | Cost | How to start |
|---|---|---|---|
| **Offline reference** (default) | A scripted knowledge base for Adam, focal loss and scaled dot-product attention. **Not an LLM.** Everything after generation (Docker execution, verdicts, experiments, reports, ZIP) is real. | none | `Start-ReproForge.cmd` |
| **Gemini** | Google Gemini generates interpretations, tests, code and repairs for uploaded papers. Scope and library restrictions apply. | free-tier quota | `.\Start-ReproForge.cmd --gemini` |

To switch modes, wait for active runs to finish, close the two ReproForge terminals and leave Docker Desktop running. Run the desired command from the project root. For Gemini, confirm the project is on the free tier before answering Y. The launcher cannot check billing or quota. Keep `GEMINI_API_KEY` and `GEMINI_MODEL` in the [private backend settings](windows-native/README.md). The launcher checks which provider the server loaded. Only a new run can confirm live model access. The browser asks before sending paper content to Gemini. Stop at the first quota error.

Every report states which provider produced it. The "Interactive examples" in the UI are separate, clearly labeled illustrations and never produce reports.

## How it works

Four agent roles, coordinated by a custom Python state machine (no LangGraph) with persistent checkpoints, budgets and cancel/resume:

1. **Research Understanding** extracts equations, claims (each with a page and a verbatim excerpt) and missing details; claims not found in the paper are dropped.
2. **Scientific Verification** writes tests from the paper only, never seeing the code. Tests are frozen (SHA-256) before the implementation exists. Later amendments need a recorded justification. Verdicts are computed deterministically from executed results.
3. **Implementation** plans and writes the code, and repairs it from test evidence. A guard rejects repairs that change defaults or interfaces to satisfy a test.
4. **Debugging and repair** is a rule-based diagnosis service (test defect, implementation bug, missing library, numerical instability, resource limit, ...) that decides the next action: repair the code, have the verifier review or amend a test, investigate the environment, or stop.

An Experimentation agent pre-registers sensitivity experiments for each unspecified detail (the assumption registry) before running any of them.

Scientific rules enforced in code and covered by tests: skipped tests never count as passes or failures; broken or rejected tests make a claim *inconclusive*, never *contradicted*; NaN/infinite or missing measurements are unusable; a claim is *supported* only by executed evidence; comparisons with paper numbers require a matching metric and protocol.

Generated code only ever runs in Docker: no network, non-root, read-only root, all capabilities dropped, CPU/memory/process/time limits, output caps. There is no host-execution fallback.

## Verify

```powershell
.\windows-native\Verify-ReproForge.cmd           # full offline backend suite + Docker security tests, timestamped report
Set-Location frontend
npm.cmd test
npm.cmd run build
# browser end-to-end (real backend + Docker): start both servers, then
npm.cmd run e2e                                 # 18-step journey in Edge/Chrome
```

Results, evidence and honest limitations: **[docs/FINAL_VERIFICATION_REPORT.md](docs/FINAL_VERIFICATION_REPORT.md)**.

## Project layout

| Location | Purpose |
|---|---|
| `Start-ReproForge.cmd` | Windows launcher, offline by default with an optional Gemini mode |
| `windows-native/` | FastAPI backend, agents, orchestrator, Docker sandbox, tests, verification tools |
| `frontend/` | React + TypeScript + Vite + Tailwind interface, browser tests in `e2e/` |
| `docs/` | Final verification report, API contract, frontend integration, benchmark, demo script, historical reports |

Private data (API key, database, uploads, historical Gemini evidence, installed packages) lives outside the repository. On the original PC `windows-native/.local-home` points to it; on any other PC it is absent and the project uses its own `.venv` and `backend/storage`, which are git-ignored. Never commit `.env` files.

## Documentation

- [Final verification report](docs/FINAL_VERIFICATION_REPORT.md) (start here)
- [Two-minute demo script](docs/DEMO_SCRIPT.md)
- [API documentation](docs/API_DOCUMENTATION.md) and [frontend integration](docs/FRONTEND_INTEGRATION.md)
- [Benchmark results](docs/BENCHMARK_RESULTS.md) and [Gemini validation, 24 Dec](docs/GEMINI_VALIDATION_REPORT.md) (historical)
- [Windows setup](windows-native/README.md) and [frontend setup](frontend/README.md)

## Troubleshooting

| Symptom | Fix |
|---|---|
| Header shows **Disconnected** | Backend not running. Use `Start-ReproForge.cmd`; open the UI at `http://localhost:5173` (not `127.0.0.1`, CORS allows only `localhost`). |
| **Docker unavailable**, Start Run disabled | Start Docker Desktop and wait for the engine; check `http://localhost:8000/api/v1/health`. |
| Sandbox image missing | `docker build -t reproforge-sandbox:latest windows-native\backend\sandbox` |
| Port 8000 or 5173 in use | Close the earlier ReproForge windows, or the program using the port. |
| "Application Control policy blocked" on a package | Smart App Control blocks an unsigned binary. Use the pinned package set from the lock file; do not disable the protection. |
| 3D example is blank | Needs WebGL 2; it is an illustration only, real runs do not need it. |
