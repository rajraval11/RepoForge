# Windows migration and verification · 23 December 2026

**Archive note, 24 December 2026.** The pre-migration source now lives in the local `../backend/legacy-source.zip`. This report describes the migration at the time it was tested. See [current verification](../BACKEND_REMAINING_WORK.md) for the newer results.

## Outcome

The native Windows backend starts with no LangGraph, LangSmith or meteorjson in its runtime. The original backend and historical evidence remain in the sibling `backend` folder. Only the `windows-native` copy changes runtime behavior. This workspace has no Git history, so the separate copy provides rollback.

## Dependency audit

The audit followed installed distribution METADATA from both original requirement files, including enabled Uvicorn extras and Windows CPython 3.13 markers. The installed closure was 91 packages excluding pip. Removing the two direct graph requirements leaves 73, with zero missing dependencies in the audited set and no change to any retained version. [The audit](dependency-audit.json) preserves the original edges and 18 removed versions. [The Windows lock](backend/requirements.windows.lock.txt) contains the retained packages.

| Original path | Direct consumer of meteorjson 3.13.0 |
|---|---|
| langgraph → langgraph-sdk | langgraph-sdk 0.4.17 |
| langgraph-checkpoint-sqlite | langgraph-checkpoint-sqlite 3.2.0 |
| langgraph → langchain-core → langsmith | langsmith 0.18.2 |

Removing only the SDK would leave two independent dependency paths. Native import checks found no meteorjson, langgraph, langchain_core, langsmith or xxhash. The old Windows virtual environment still contains its original binary by design. The new environment excludes it entirely.

## Orchestration

The existing four agent modules, Docker policy, sandbox runner and service code were retained. `RunExecutor` now dispatches through a fixed set of 15 node names using the existing conditional transitions. It performs cancellation and usage checks at the step boundaries. The existing 80-step limit, repair and experiment budgets, source versioning, frozen tests and SSE publication remain in place.

Each run has one versioned JSON record under `workflow_checkpoint/current` in the existing SQLite records table. It stores the next node, state, provider, model and step count. The checkpoint is saved after each completed step. Terminal status and terminal checkpoint are committed together. An interrupted worker is marked failed and resumable at server startup. An invalid cursor or provider/model mismatch prevents resume. Diagnosis inputs survive a worker restart.

A crash during a step can cause that unfinished step to be repeated. External calls and intermediate file writes do not share a transaction with the cursor. The design provides step-boundary recovery, without an exactly-once guarantee for external effects. Use one server worker. Legacy LangGraph checkpoint serialization is not imported.

## Measurements

[Full pytest XML](offline-tests.xml) records **122 collected, 97 passed, 25 skipped, 0 failed and 0 errors**. The Windows launcher independently repeated the result. No skipped case counts as a pass.

| Area | Passed | Skipped |
|---|---:|---:|
| Unit | 68 | 1 |
| API security | 14 | 0 |
| Docker isolation | 0 | 12 |
| Frontend contract | 2 | 3 |
| Local API and persistence | 5 | 0 |
| New workflow integration | 5 | 0 |
| Existing pipeline | 3 | 9 |

Three earlier pipeline checks for unsupported input and runtime/token exhaustion now run without unnecessary Docker gating. The new workflow tests use controlled sandbox responses to verify routing, repair, cancellation, experiment limits and recovery. Those fixtures do not establish scientific correctness or actual container isolation.

- **Native startup** passed on Windows x64 CPython 3.13.12 with SQLite 3.50.4 and the 73 retained package versions. The Windows Store aliases were inaccessible to the managed shell, so verification used the isolated interpreter bundled with MySQL Workbench. The package cache was staged in a temporary profile for these checks. Standard pip installation on a fresh PC was not tested.
- **HTTP** passed on port 8000 with CORS for localhost port 5173. A real offline upload of the held-out paper followed the expected partial path through four steps, streamed events, replayed from an ID and downloaded a valid ZIP with no fabricated assertions.
- **Restart** passed across separate Python processes. The first process stopped after extraction. Startup detected the orphan, the resume endpoint continued from requirements, and the event history contained exactly one PDF parse. The partial report and ZIP were available.
- **Schema** matched all 21 OpenAPI paths and the complete schema. SHA-256 of sorted JSON for both versions was `803a9f3edda79e8321b2982fd21f8b1ab3378a066d8a4b86751d3c40910f789f`. A frontend application was not present for a browser test.
- **Alembic** upgrade, model comparison, downgrade and re-upgrade passed against a temporary database with no drift.
- **Gemini** SDK import passed. No real model requests, tokens or billing changes occurred. Live performance is unverified.

## Remaining checks

The managed session denied access to the Docker Desktop Linux engine pipe. This accounts for 24 skips. Windows denied symlink creation for one unit test. Verify Docker integration on the desktop and repeat the test command with the standard sandbox image before relying on a live research run. Windows remains the backend host. Docker Desktop may use its own WSL2 engine internally without requiring the user to manage Ubuntu.
