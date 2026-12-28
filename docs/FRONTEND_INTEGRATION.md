# Frontend integration on port 5173

> **Integration status, 25 December 2026.** The React frontend in `frontend/` talks only to this FastAPI service; the old Express server and simulated results are gone. It was verified in a real browser (Edge) against a real backend and Docker: 17-step journey in `frontend/e2e/journey.mjs`, and all 18 saved genuine Gemini runs on all four screens with `frontend/e2e/saved-runs.mjs`. See [FINAL_VERIFICATION_REPORT.md](FINAL_VERIFICATION_REPORT.md) section K.
> - **Routing:** the screen and run id live in the URL hash (`#/workbench/run-abc`), so refresh and the back button return to the same place.
> - **Endpoints used:** health, projects, runs, run, cancel, resume, paper, extraction, claims, graph, files, file, versions, tests, experiments, assumptions, report, download, events. The extraction is requested only after the extraction stage finishes (run progress 0.18 or more).
> - **Status colours:** green = supported, passed, completed; amber = partial, partially supported, inconclusive; red = contradicted, failed, error; blue = queued, running; grey = not tested, skipped, cancelled.
> - **Evidence graph:** the Visual Explorer draws the run's real nodes and links (equations, claims, code, tests, experiments, assumptions) and colours them by their recorded verdict or status.
> - **Report fields used by the UI:** `scope`, `provider` (`{name, model}`), `limitations`, `test_runs`, `diagnoses`, `repairs`, `test_amendments`, `summary`.
> - **CORS:** only `http://localhost:5173` is allowed by default. Open the UI at `localhost`, not `127.0.0.1`.

> **The backend is frozen as of 24 December 2026** (final reliability pass, [GEMINI_VALIDATION_REPORT.md](GEMINI_VALIDATION_REPORT.md) §8). No route, schema field or event type changed in that pass, so the contract below is final. These behavior changes affect what the UI shows:
> - **Claims:** a claim whose tests could not run because a library is missing is now `inconclusive` (it was `not_tested`). Tests the reviewer rewrote that still fail unconfirmed also give `inconclusive`. `verdict_reason` reads "test errors or invalid tests prevented evaluation of this claim".
> - **`tests/conftest.py`:** always has `author: "system"` in `/files` and the file history. Show it as framework-owned, not as model output.
> - **Logs:** new `log` events "Sandbox libraries given to the verification agent …" and "Pre-freeze test correction (…)". Render them as ordinary timeline entries.
> - **`environment.json`:** in the ZIP, it is now written at test generation (when the sandbox probe succeeds), so it is usually present even when a run stops before experiments.

The development server connects automatically to `http://localhost:8000/api/v1`. Never put a Gemini credential into browser configuration.

## Production routing

Serve the built frontend from the website root. Forward `/api/v1/*` to FastAPI on the same public origin, preserving the full request path. Handle API requests before any SPA fallback. Allow uploads, HTML and ZIP responses, and unbuffered SSE streaming. Production ignores saved development server addresses. Verify that `/api/v1/health` returns JSON through the deployed domain. Protect the service and isolate user data before allowing public access.

## Client sequence

1. Read health. For fresh jobs require `orchestration_available` and `sandbox.available`. For Gemini also check `gemini_configured`. This only indicates a key exists. `archive_preview=true` means browse existing results only.
2. Create a project. A blank or whitespace-only name returns 422. Send the PDF with `FormData.append("file", pdf)`. Let the browser set the multipart boundary. Upload an optional dataset (CSV, JSON, NPY or NPZ, at most 4 MiB) before starting a job. While a run is active the server rejects paper and dataset replacement with `409 RUN_ACTIVE`, so disable those controls until the run is terminal. Show `error.details.reason` for `INVALID_DATASET` and `error.details.limit_bytes` for `DATASET_TOO_LARGE`.
3. POST the run budget and keep both IDs. Display progress as a fraction from 0 to 1. Stage can initially be null.
4. Listen to SSE and fetch updated artifact lists when needed. Store a cursor per run. Reconnect after resume using the last cursor. Never execute source returned by the API or render it as raw HTML.
5. On a terminal event, fetch the run again. Read the JSON report and offer the HTML link. Respect `PACKAGE_NOT_READY`. The ZIP is a binary download and includes untrusted Python.

## Browser example

```js
const api = "http://localhost:8000/api/v1";

async function request(path, init) {
  const response = await fetch(api + path, init);
  if (!response.ok) throw (await response.json()).error;
  return response.status === 204 ? null : response.json();
}

function watch(runId, render, finish) {
  const key = "rf:last:" + runId;
  const path = "/runs/" + encodeURIComponent(runId);
  const last = sessionStorage.getItem(key);
  const source = new EventSource(api + path + "/events" +
    (last ? "?after=" + encodeURIComponent(last) : ""));
  const terminal = new Set(["completed", "partial", "failed", "cancelled"]);
  let closed = false;
  async function reconcile() {
    const run = await request(path);
    if (terminal.has(run.status) && !closed) {
      closed = true;
      source.close();
      finish(run);
    }
  }
  source.onmessage = ({data}) => {
    const event = JSON.parse(data);
    if (sessionStorage.getItem(key) === event.id) return;
    render(event);
    sessionStorage.setItem(key, event.id);
    if (["run_completed", "run_failed", "run_cancelled"].includes(event.type))
      reconcile().catch(console.error);
  };
  source.onerror = () => reconcile().catch(console.error);
  return () => { closed = true; source.close(); };
}
```

SSE frames use `id` and JSON `data` without a named event field. Read `event.type` inside `onmessage`. Each payload has `id`, `run_id`, `type`, `stage`, `message`, `timestamp` and `payload`. The server proposes a 2-second reconnect delay and emits keep-alive comments while idle. `Last-Event-ID` takes precedence over `?after=`. An unknown cursor replays from the beginning, so deduplicate by ID in the event store.

| Signal | UI behavior |
|---|---|
| `stage_changed`, `log` | Update timeline and run status |
| `artifact_created`, `test_completed`, `experiment_completed` | Refresh the affected evidence |
| `run_completed` | Check `payload.status`. Both `completed` and `partial` use this event. |
| `run_failed`, `run_cancelled` | Show recorded error or cancellation and offer resume where appropriate |
| `RUN_ACTIVE` on create, resume, upload or delete | Another run of this project is queued or running (`error.details.active_run_id` when known), or a worker is still shutting down. Offer to open that run. Retry once after it becomes terminal. |
| `LLM_QUOTA_EXHAUSTED` | Stop Gemini requests. Do not automatically retry or switch providers. |

Use `/runs/{r}/download` directly as a link, or read `response.blob()` after checking the status. The server exposes `Content-Disposition`. For claims display the source page and excerpt alongside `supported`, `partially_supported`, `contradicted_under_tested_conditions`, `inconclusive` or `not_tested`. Preserve skipped/error labels and null values.

For claims, `supported` and `contradicted_under_tested_conditions` always come from executed tests or a usable numeric comparison. Render `inconclusive` (errors or unusable data) differently from `not_tested` (no evidence attempted). The report `summary.comparisons` counts `consistent`, `inconsistent` and `unusable` comparisons.

## Verification boundary

**Verified on 24 December 2026 against a real server, real HTTP and real Docker**, with the offline scripted provider. See [OFFLINE_VERIFICATION_REPORT.md](OFFLINE_VERIFICATION_REPORT.md):
- all 25 operations, and CORS preflight from `http://localhost:5173`;
- complete Adam, focal-loss and attention runs with incremental SSE;
- cancel and resume with `Last-Event-ID` replay;
- recovery after a hard server kill;
- report JSON and HTML, and ZIP download parity with `/tests`;
- the three focal-loss contract tests, which now run.

A browser test with the actual frontend is still unverified, because no frontend source is in this workspace.

**Gemini mode over HTTP was verified on 24 December** with four live runs through `Start-ReproForge.cmd --gemini` and the same client flow. SSE streaming, verdicts, the report and ZIP all worked. Live runs often end `partial`: render `partial`, `inconclusive` and `not_tested` as normal outcomes, not as errors. See [GEMINI_VALIDATION_REPORT.md](GEMINI_VALIDATION_REPORT.md). New `diagnoses` categories are `test_defect` and `resource_limitation`. A rejected repair has `rejected: true` in `/report` → `repairs`.

## Connect the frontend

```powershell
# Backend (project root, Docker Desktop running)
.\windows-native\Start-ReproForge.cmd
# Health must show orchestration_available=true and sandbox.available=true
Invoke-RestMethod http://localhost:8000/api/v1/health
```

Open the app at `http://localhost:5173` so the origin matches CORS. Keep the backend window open. Ctrl+C stops it.
