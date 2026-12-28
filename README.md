# ReproForge AI

**PS15 · Autonomous research paper-to-code implementation agent**

ReproForge turns an algorithm in a research PDF into Python, tests it in Docker and shows which claims the results support. Select a claim to trace it back to a page, an equation, the generated code and the exact tests that ran.

[Recorded evidence](docs/DEMO_EVIDENCE.html) · [Two-minute walkthrough](docs/DEMO_SCRIPT.md) · [Benchmark](docs/BENCHMARK_RESULTS.md) · [Verification report](docs/FINAL_VERIFICATION_REPORT.md)

## Review the project in two minutes

1. Clone the repository or select **Code → Download ZIP** on GitHub and extract it. Open `docs/DEMO_EVIDENCE.html` locally in a browser. GitHub's file viewer shows the HTML source.
2. Expand **LayerNorm** and follow a quotation to its page in the linked PDF and the names of its tests.
3. Compare it with **Attention**. All six generated tests passed, but an experiment needed an unavailable library. The run is marked **partial**.

The recorded page works without a server, Docker or API key. It shows historical Gemini results. For a live local run, follow the Windows setup below.

<details>
<summary>View a recorded Adam run in Visual Explorer</summary>

![An Adam bias-correction claim linked to its equations, implementation, executed tests and parameter sweeps](docs/images/adam-evidence.png)

Offline reference run captured on 25 December 2026. The layout has since changed. The selected claim links to four passing tests and a warning about how well those tests detect incorrect implementations.

</details>

## Run locally on Windows 11

Install **Python 3.13 x64**, **Node.js 24** and **Docker Desktop** with its Linux engine running. The first installation needs internet access. Run these commands in PowerShell from the repository root.

```powershell
py -3.13 -m venv windows-native\.venv
.\windows-native\.venv\Scripts\python.exe -m pip install --only-binary=:all: --no-deps -r windows-native\backend\requirements.windows.lock.txt
.\windows-native\.venv\Scripts\python.exe -m pip check
npm.cmd --prefix frontend ci --ignore-scripts
docker build -t reproforge-sandbox:latest windows-native\backend\sandbox
.\Start-ReproForge.cmd
```

For subsequent launches, run only `.\Start-ReproForge.cmd`. Use `.\Start-ReproForge.cmd --check` to inspect prerequisites without starting the services.

Open [the workspace](http://localhost:5173), choose the bundled Adam example or upload [adam.pdf](windows-native/backend/benchmarks/papers/adam.pdf), then select **Start Run**. Follow the activity stream, inspect **Visual Explorer**, then open the report or download the ZIP. Close both terminal windows to stop the services.

### Choose a provider

| Mode | What it does | Launch from the repository root |
|---|---|---|
| Offline reference | Scripted generation for supported Adam, focal loss and scaled dot-product attention papers. Tests, experiments and reports run through the real pipeline. No API key needed. | `.\Start-ReproForge.cmd` |
| Gemini | Uses the model for new papers, test design, implementation and repair. Paper content is sent to the provider and requests use quota. | `.\Start-ReproForge.cmd --gemini` |

For Gemini, create a private `windows-native/.env` containing `GEMINI_API_KEY` and `GEMINI_MODEL`, one assignment per line. The [configuration example](windows-native/backend/.env.example) lists the settings. Confirm free-tier access and quota before launching. The launcher cannot check billing. Stop both services before switching providers. Interactive examples in the UI are illustrations and produce no run evidence.

## How verification works

```mermaid
flowchart TD
    UI["React workspace"] <-->|"HTTP and live events"| API["FastAPI and Python state machine"]
    API <-->|"Checkpoints and run history"| DB[("SQLite")]
    API --> U["Understanding agent · PDF claims and equations"]
    U --> V["Verification agent · freeze independent tests"]
    V --> I["Implementation agent · generate code"]
    I --> D["Docker sandbox · execute tests"]
    D --> Q{"Diagnose results"}
    Q -->|"Review a suspect test"| V
    Q -->|"Repair code within budget"| I
    Q -->|"Check assumptions"| E["Experimentation agent · design parameter sweeps"]
    E --> S["Docker sandbox · execute experiments"]
    S --> R["Claim verdicts, HTML report and ZIP"]
    Q -->|"Stop or report partial evidence"| R
```

The verifier writes tests before implementation and records their hashes. Changes to a frozen test require a recorded justification. A rule-based diagnosis service decides when to request a review or repair. The state machine enforces token, time, repair and experiment budgets and supports cancellation and resume.

Generated code executes only inside Docker with networking disabled, a non-root user, a read-only root filesystem, dropped capabilities and resource limits. Skipped tests contribute neither passes nor failures. Comparisons to paper metrics require a matching protocol.

## What the experiments showed

| Recorded Gemini evaluation | Outcome |
|---|---|
| Five component papers | Four completed. Attention was partial. All 38 generated test cases passed across the five runs. |
| Two harder tasks with fixed interfaces | Single prompt, self-test with repair and ReproForge each passed 16/16 hidden checks. Both ReproForge runs ended partial because of defects in their own tests. |
| Cost of verification on those two tasks | 30,138 tokens for ReproForge versus 3,266 for a single prompt, about 9.2×. |
| Ablation | Interrupted before evaluation. No comparison result is available. |

These trials demonstrate a traceable record of tests and repairs. They show no accuracy gain over a single prompt on the two controlled tasks. Generated tests can be wrong. ReproForge targets CPU-friendly components and sensitivity experiments. It does not reproduce full training runs.

## Verify a checkout

With the app stopped and Docker ready, run the backend suite, frontend tests and production build. Check skipped counts separately.

```powershell
.\windows-native\Verify-ReproForge.cmd
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

For the browser journey, start the offline app first, then run `npm.cmd --prefix frontend run e2e` in another terminal with Edge installed.

## Troubleshooting

| Symptom | Check |
|---|---|
| Disconnected | Inspect [API health](http://127.0.0.1:8000/api/v1/health) and use `http://localhost:5173` for the browser origin. |
| Docker unavailable | Start Docker Desktop, check `docker version` for a server section and build the image with the command above. |
| Port in use | Close earlier app windows using ports 8000 or 5173. |
| Windows blocks a dependency | Follow the [native installation guide](windows-native/README.md) with the pinned packages and keep security controls enabled. |
| A 3D illustration is blank | The illustration requires WebGL 2. Real runs can still be inspected without it. |

## Project guide

| Location | Contents |
|---|---|
| [Backend](windows-native/README.md) | Native Windows setup, FastAPI, SQLite, orchestration, agents and Docker |
| [Frontend](frontend/README.md) | React, TypeScript, Vite and browser checks |
| [API](docs/API_DOCUMENTATION.md) · [Frontend integration](docs/FRONTEND_INTEGRATION.md) | Routes, schemas, event streaming and downloads |
| [Verification tools](windows-native/verification/README.md) · [History](docs/history/README.md) | Test utilities, earlier audits and migration evidence |

Keep credentials, uploaded papers, local databases and private run logs out of Git. A new checkout uses its own virtual environment and local storage. It does not need the original development machine's private data.
