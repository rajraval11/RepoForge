# ReproForge HTTP API

Base URL is `http://localhost:8000/api/v1`. OpenAPI is at `/openapi.json` and the interactive explorer is at `/docs`. All examples below use local development. No application authentication layer is configured. Bind to loopback and keep the service private.

## End-to-end example

Use Bash in `windows-native/backend` with the full server running. These commands illustrate the contract. The archive preview only supports reads.

```bash
api=http://localhost:8000/api/v1
curl -fsS "$api/health"
pid=$(curl -fsS -H 'Content-Type: application/json' -d '{"name":"Adam demo"}' "$api/projects" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
curl -fsS -F 'file=@benchmarks/papers/adam.pdf;type=application/pdf' "$api/projects/$pid/paper"
rid=$(curl -fsS -H 'Content-Type: application/json' -d '{"max_runtime_seconds":600,"max_repair_iterations":2,"max_experiments":2,"max_tokens":30000}' "$api/projects/$pid/runs" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
curl -NfsS "$api/runs/$rid/events"
curl -fsS "$api/runs/$rid"
curl -fsS "$api/runs/$rid/claims"
curl -fsS "$api/runs/$rid/report"
curl -fsS "$api/runs/$rid/download" -o "$rid.zip"
```

## Endpoints

All paths below are relative to the API base. Identifiers shown as `{p}` and `{r}` are opaque project and run IDs.

| Method | Path | Behavior |
|---|---|---|
| GET | `/health` | Liveness, provider, key-present flag, orchestration readiness and Docker image check |
| GET, POST | `/projects` | List projects or create with `name` (1–200 characters, trimmed, must not be blank) and optional `objective` (up to 4,000; blank becomes `null`). Creation returns 201, and the project is usable by the very next request. |
| GET, DELETE | `/projects/{p}` | Fetch or permanently remove the project and its stored run artifacts. Active workers block deletion. Success returns 204 for DELETE. |
| POST | `/projects/{p}/paper` | Multipart `file`, PDF, 1–60 pages, at most 25 MiB by default. Returns updated project with 201. 409 `RUN_ACTIVE` while a run of the project is active. |
| GET | `/projects/{p}/paper` | Metadata, page text, tables and warnings. Use `?format=pdf` or an Accept header for the original PDF. |
| POST | `/projects/{p}/dataset` | Replace optional dataset via multipart `file`. CSV, JSON, NPY or NPZ, **at most 4 MiB** (the 5 MiB sandbox input limit minus 1 MiB reserved for generated code). Content is checked structurally, see [Datasets](#datasets). Returns 201. 409 while a run of the project is active. |
| GET | `/projects/{p}/extraction` | Latest structured requirements and current claims. 404 until available. |
| GET, POST | `/projects/{p}/runs` | List runs or queue one with a PDF and optional JSON budget. Returns 201 on creation. |
| GET | `/runs/{r}` | Status, progress, stage, provider, config, usage, nullable error and summary, timestamps |
| POST | `/runs/{r}/cancel` | Request a stop at the next safe point. Poll until terminal. |
| POST | `/runs/{r}/resume` | Requeue a failed or cancelled run with the same ID. Uses the last checkpoint when available. 409 `RUN_ACTIVE` if another run of the same project is active. |
| GET | `/runs/{r}/events` | Persistent SSE with header or query cursor. Details in [frontend notes](FRONTEND_INTEGRATION.md). |
| GET | `/runs/{r}/claims`, `/runs/{r}/graph` | Claim evidence and verdicts, or graph nodes and edges |
| GET | `/runs/{r}/tests`, `/runs/{r}/experiments`, `/runs/{r}/assumptions` | Arrays of evidence records, possibly empty during execution |
| GET | `/runs/{r}/files`, `/runs/{r}/versions` | Current metadata and append-only version history |
| GET | `/runs/{r}/file?path=reproduction%2Fadam.py&version=1` | Text, language, version, latest version and SHA-256. Omit version for latest. |
| GET | `/runs/{r}/report` | JSON after termination. Use `?format=html` for the human-readable report. |
| GET | `/runs/{r}/download` | Attachment of type `application/zip` if built. Failed or cancelled runs can lack a package. |

## Run settings

| Request field | Default | Allowed |
|---|---:|---|
| `max_runtime_seconds` | 600 | 30–3600 |
| `max_repair_iterations` | 3 | 0–10 |
| `max_experiments` | 5 | 0–20 |
| `max_tokens` | 50000 | 1000–2000000 |
| `objective` | project objective | up to 4000 characters |

The HTTP schema sets these defaults. The budget is checked between steps and before model calls. An individual in-flight call can exceed the remaining estimate. The API token counter is telemetry and cannot enforce a billing tier.

## Errors and evidence

```json
{"error":{"code":"PAPER_REQUIRED","message":"Upload a paper before starting a run","details":null}}
```

Expect 400 for invalid input, 404 for unavailable resources, 409 for state conflicts, 413 for limits, 415 for unsupported files and 422 for schema errors. A 503 with `ORCHESTRATION_UNAVAILABLE` prevents queuing when native workflow imports fail. A job can fail after HTTP 201. Inspect `run.error.code` for causes such as `SANDBOX_UNAVAILABLE`, `LLM_QUOTA_EXHAUSTED` or `INTERRUPTED`.

A completed run can have untested claims. Test statuses are `passed`, `failed`, `skipped` and `error`. Only pass/fail assertions contribute to the executed pass rate. An empty denominator yields null. A missing metric stays null.

### Conflicts

| Code | When |
|---|---|
| `409 RUN_ACTIVE` | Creating a run, resuming a run, replacing the paper or dataset, or deleting the project while any run of that project is queued or running. `details.active_run_id` names the blocking run when known. Each project can have at most one active run, enforced by the database even under concurrent requests. |
| `409 RUN_NOT_RESUMABLE` | Resume of a run that is not `failed` or `cancelled` |
| `409 PAPER_REQUIRED` | Starting a run before a paper is uploaded |

### Datasets

| Code | Meaning |
|---|---|
| `413 DATASET_TOO_LARGE` | Over the enforced limit. `details` has `limit_bytes`, `sandbox_input_limit_bytes` and `reserved_for_code_bytes`. |
| `415 INVALID_DATASET` | Content failed structural checks. `details.format` and `details.reason` explain why. |
| `415 UNSUPPORTED_DATASET_TYPE` / `UNSUPPORTED_MEDIA_TYPE` | Wrong extension or MIME type |

CSV must be UTF-8 with a non-empty header and the same column count on every row. JSON must be a non-empty object or array without NaN or Infinity. NPY needs a valid header, a non-object dtype, a non-empty shape and an exact payload length. NPZ may contain only plain `.npy` members, each checked the same way, with at most 64 MiB decompressed. Pickled or object arrays are always rejected and never loaded. Accepted datasets are copied into each experiment's sandbox workspace as `data/<filename>`. No host directory is mounted, and the backend never executes them on the host.

### Evidence rules

A claim is `supported` or contradicted only by executed tests or by a **usable** comparison against the paper. A comparison is usable when the experiment completed, `comparison_valid=true`, the reported metric has the same name as the measured primary metric, the reported value is finite, every measurement is finite, and a tolerance was pre-registered. The verdict is computed from the numbers, never from the conclusion text. Unusable comparisons and test errors give `inconclusive`. Skipped tests and experiments that were never run give `not_tested`. Report `summary` now also contains `experiments_with_usable_measurements` and `comparisons` (counts of `consistent`, `inconsistent` and `unusable`). Each experiment's `metrics.comparison` records the decision and its reason.
