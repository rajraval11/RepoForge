# Offline verification report · 24 December 2026

> **Superseded by the 25 December final report.** Counts here are historical. See [FINAL_VERIFICATION_REPORT.md](../FINAL_VERIFICATION_REPORT.md) for the latest results.

> Historical report. Paths refer to the original testing layout. The [Windows guide](../../windows-native/README.md) lists the current locations for saved runs and verification evidence.

> **Superseded counts, later on 24 December.** After the final reliability pass (backend frozen), the suite is **259 collected, 258 passed, 1 skipped, 0 failed** (`windows-native/verification/reports/20261224-180603/`). After genuine Gemini validation it was 248 collected, 247 passed, 1 skipped (`…/20261224-172022/`), and live HTTP checks were 9/9. New since this report:
> - bounded sandbox output collection;
> - token-budget reservation and request timeout;
> - the test-tuning guard;
> - reviewer-rejected tests, import failures and Hypothesis setup defects treated as non-evidence;
> - one syntax correction for generated tests;
> - the unchanged-repair and torch-gated-suite routes.
>
> See [GEMINI_VALIDATION_REPORT.md](GEMINI_VALIDATION_REPORT.md). The text below is the offline record as it stood earlier that day.

**Scope.** Critical offline backend fixes and verification of `windows-native/backend`. **No Gemini request was made and no Gemini token was used.** Every run used the scripted `offline_reference` provider. Research code executed for real inside the Docker sandbox, but that code, its tests and its repairs are authored fixtures, not model output. Nothing here is evidence of LLM capability.

## 1. Results at a glance

| Measure | Before this work | After |
|---|---|---|
| Full suite, documented in `BACKEND_REMAINING_WORK.md` (Docker unreachable then) | 98 passed, 25 skipped, 0 failed (123 collected) | — |
| Full suite, unchanged code, Docker running (my baseline) | 122 passed, 1 skipped, 0 failed (123) | — |
| Full suite through `Verify-ReproForge.cmd` → `Start-ReproForge.cmd --test` | — | **229 passed, 1 skipped, 0 failed, 0 errors (230)** in 351 s |
| Live HTTP checks against a real Uvicorn server and real Docker | — | **9/9 passed** |
| Launcher `--check` / `--smoke` | — | Both pass (Python 3.13.14, 73 pins, offline) |
| Alembic, fresh database and migration 0002 | — | Upgrade, no drift, downgrade, re-upgrade; 0002 dedupe verified |

The only skipped test is `tests.unit.test_security_units::test_safe_join_blocks_symlink_escape`, skipped because Windows did not permit this account to create symlinks. It counts as not verified, not as passed. Raw evidence is in `windows-native/verification/reports/20261224-152937/` (JUnit XML, full output, summary) and `windows-native/verification/live-checks-20261224-153605.json`.

## 2. Docker: what was actually wrong

The earlier report said the managed session was denied access to the Docker Desktop engine pipe, and 24 Docker tests skipped. Today the cause was simpler: **Docker Desktop was not running.** There were no Docker processes, `com.docker.service` was stopped, the `docker-desktop` WSL distro was stopped, and no `docker*` pipe existed. This shell could list processes and pipes normally. I started Docker Desktop normally and changed no setting or permission. From then on this session reached the engine (server 29.9.3, linux/amd64) and image `reproforge-sandbox:latest` (`sha256:c45a2b14…`, user 10001). All Docker-dependent tests then **executed**, none skipped. No security setting, Docker limit or execution policy was weakened.

## 3. Bugs fixed

| # | Priority | Bug | Fix |
|---|---|---|---|
| 1 | P0 | An experiment with zero rows, a declared reported metric and `comparison_valid=true` made a claim with no tests `supported`. The verdict was decided by parsing the conclusion text, and "no data" counted as "no disagreement". | New `comparison_outcome()` in `experiment_runner.py` decides consistent, inconsistent, unusable or not comparable **from stored numbers only**. It requires a completed run, a matching metric name, a finite reported value, every row finite (no NaN, inf, missing or non-numeric values), a valid tolerance and at least one measurement. `compute_verdicts` uses only usable comparisons. A declared but unusable comparison gives `inconclusive` when no other evidence exists, never `supported`. |
| 2 | P0 | The same text check made an empty comparable experiment an `unexplained_scientific_discrepancy` diagnosis. | `diagnose_discrepancy` uses `comparison_outcome` and fires only on a numerically decided mismatch. |
| 3 | P1 | An experiment that completed without usable data marked its assumption `investigated`. | `apply_experiments` requires finite, complete measurements. Otherwise the assumption is `not_investigated`, with a reason. Single-value runs say sensitivity is unknown. |
| 4 | P1 | Malformed experiment output (`json.loads(raw)["rows"]`), malformed rows or a sandbox input rejection raised, failing the whole run as `INTERNAL_ERROR`. | Each is now a recorded `failed` experiment with a reason and no metrics. |
| 5 | P1 | Datasets up to 20 MiB were accepted, but the sandbox accepts only 5 MiB of total input, so they failed later at run time. | The enforced limit is `dataset_limit_bytes` = min(configured, 5 MiB sandbox limit − 1 MiB code reserve) = **4 MiB**. Uploads over it get `413 DATASET_TOO_LARGE` with the limits in `details`. **The sandbox limit is unchanged.** |
| 6 | P1 | A six-byte NPY containing only the magic header passed validation. NPZ members were not checked, and CSV was checked only in the first 64 KiB. | NPY: the header parses, the dtype is not an object, the shape is non-empty, and the payload length equals header plus count × itemsize, then a final `np.load(allow_pickle=False)`. Pickle is never enabled. NPZ: CRC-checked container, plain `.npy` members only, every member checked the same way, a 64 MiB decompressed cap with bounded reads. CSV: full UTF-8 (BOM allowed), strict parsing, non-empty header, consistent column count. JSON: no NaN or Infinity, non-empty object or array at top level, recursion depth guarded. Errors are `415 INVALID_DATASET` with `details.format` and `details.reason`. |
| 7 | P2 | Whitespace-only project names were accepted (stored as an empty string after stripping). | The `ProjectCreate` validator trims names and rejects blank ones with 422. A blank objective becomes `null`. |
| 8 | P2 | The paper or dataset could be replaced while a run was executing. | Upload endpoints return `409 RUN_ACTIVE` with `details.active_run_id` while any run of the project is queued or running, or has a live worker. Paper writes use an atomic replace. Dataset replacement stages the new file and swaps directories, so a failed upload keeps the old dataset. |
| 9 | P2 | Resume checked only the same run's worker, so a failed run could resume beside another active run of the project. | Resume re-reads the run under a per-project lock and rejects with `409 RUN_ACTIVE` if another run of the project is active. |
| 10 | P2 | Check-then-create race in run creation. | A per-project in-process lock covers create, resume, uploads and delete. Migration **0002** adds the partial unique index `uq_runs_one_active_per_project` on `runs(project_id) WHERE status IN ('queued','running')`, enforced by SQLite across processes. `IntegrityError` maps to `409 RUN_ACTIVE`. Before creating the index, the migration resolves any pre-existing duplicate active runs the same way the startup recovery does (older ones become `failed` with code INTERRUPTED and stay resumable; no row is deleted). |
| 11 | **New, P1** | **Found by live HTTP:** `POST /projects` returned 201 before its commit was visible. An immediate `POST /projects/{id}/paper` returned `PROJECT_NOT_FOUND` in 2 of 5 live sequences. `TestClient` hides this timing, so no existing test caught it. | `create_project` commits before responding, and uploads now commit explicitly too. Regression test `test_real_http_commit_visibility` runs against a real Uvicorn server. **Negative control:** with the fix removed it failed on iteration 2; with the fix restored it passes all 40 iterations. |
| 12 | **New, P2** | **Found by the crash test:** after a hard kill, the sandbox container and its volume stayed behind and survived restarts, because the `finally` cleanup never ran. | `DockerSandbox.reap_orphans()` runs at startup. It removes only `reproforge=sandbox` containers that have already exited or died, their volumes, and unreferenced `rf-vol-*` volumes older than 5 minutes. **A created or running container is never touched.** A real-Docker test confirms this. |

## 4. Historical focal-loss evidence, re-evaluated on copies

`windows-native/verification/reevaluate_history.py` copied `backend/storage/reproforge.db` and its WAL/SHM files to a temporary folder, opened the copy read-only, applied the current rules, and compared SHA-256 hashes before and after. The original stayed `9db18194…3d86a`, unchanged. Output: `windows-native/verification/historical-reevaluation.json`.

| Run | Evidence | Stored verdicts | Current rules |
|---|---|---|---|
| `run-7dbfd575c7e9` focal loss | 0 executed assertions, 7 errors, 1 module skip | 4 × contradicted_under_tested_conditions | **4 × inconclusive** |
| `run-a529d28a6bbe` focal loss retry | 0 tests (invalid generated syntax) | 4 × not_tested | 4 × not_tested (unchanged) |
| `run-98e1e69a3fac` Adam | 6/6 passed | 5 × supported | unchanged |
| `run-5d0e70a16d74` attention | 4 passed, 2 failed | 3 verdicts | unchanged |

The stored records and ZIPs were not modified.

## 5. Regression tests added (107)

| File | Tests | Covers |
|---|---:|---|
| `tests/unit/test_verdict_evidence.py` | 45 | All ten Phase 1 requirements: empty rows, the exact reported P0 record, missing metric, metric-name mismatch, missing/NaN/inf/string/bool reported values, all and partly non-finite measurements, skipped and collection-error tests, failed/unfinished/skipped experiments, stale "consistent" text on a failed run, tampered conclusion text, invalid tolerance, unlinked experiments, valid support, contradiction and mixed evidence, discrepancy diagnosis, assumption registry, malformed output through `run_experiment`, valid output round trip |
| `tests/security/test_dataset_validation.py` | 43 | Limit consistency with the sandbox, oversized and boundary uploads, the old 5.6 MB CSV, the magic-only NPY, truncated/trailing/forged/empty/object NPY without unpickling, NPZ traversal/subdirectory/foreign/empty/corrupt/object/zip-bomb cases, malformed CSV and JSON, structured API errors, sandbox-safe names, **an uploaded CSV reaching a real Docker experiment** |
| `tests/integration/test_run_consistency.py` | 14 | Blank names; 8 concurrent creates give exactly 1 run; database rejection without the lock; resume beside another active run; 6 concurrent resumes resume once; inputs frozen during a run; delete blocked; atomic dataset replacement; failed upload keeps the old dataset |
| `tests/integration/test_real_http_commit_visibility.py` | 1 | Bug 11, over real HTTP |
| `tests/security/test_sandbox_isolation.py` (+4) | 16 total | **Kernel cgroup limits read inside the container**: `cpu.max` quota = 1.0 CPU, `memory.max` = 512 MiB, swap 0, `pids.max` = 128. CapEff/CapPrm/CapBnd = 0 and NoNewPrivs = 1. `/tmp` is noexec. The crash cleanup keeps running containers. |

One existing test was rewritten, not weakened: `test_comparable_experiment_contributes_to_verdict` built experiments from conclusion text alone, which is the behavior removed in bug 1. It now builds them from measured rows and keeps all three original assertions.

## 6. Docker verification (real engine, nothing mocked)

| Guarantee | Evidence |
|---|---|
| Network disabled | No TCP connection to 1.1.1.1 or 8.8.8.8; DNS fails |
| Non-root, no host credentials | uid/gid 10001; a host `GEMINI_API_KEY` set during the test is absent; no Windows user variables |
| Read-only root filesystem, writable work and tmp | `/etc`, `/usr` and `/opt/runner` denied; `/work` and `/tmp` writable; `/tmp` noexec |
| CPU, memory and PID limits | Read from the kernel cgroup files inside the container, see §5; memory bomb contained; fork bomb limited |
| Timeout and cleanup | Infinite loop killed; no container or `rf-vol` volume left after normal runs; crash leftovers removed at restart |
| Output limit | 5 MB print capped below 250 KB |
| No Docker socket or host mounts | Socket absent; no host path in `/proc/self/mountinfo` |
| Generated implementation execution and autonomous repair | `test_full_pipeline_with_fault_injection_repairs_and_verifies` and `test_numerical_instability_is_diagnosed_distinctly`; the repair is scripted |
| Experiment execution | Every live reproduction completed its experiments in Docker; dataset reaches the sandbox (§5) |
| Cancellation and checkpoint resume | Live: cancelled during testing, resumed, completed, source not regenerated (versions [1]) |
| Cross-process recovery | Live: server hard-killed during `testing`, restarted, run marked `failed/INTERRUPTED`, resumed to `completed`, PDF parsed exactly once |
| SSE streaming and replay | Live: events arrived incrementally over about 25 s; `Last-Event-ID` tail equals the replay tail; IDs unique |
| ZIP generation and download | Every live run: CRC valid, required members present, `results/tests.json` equals API `/tests`, no unrecorded frozen-test changes |

**Docker execution is verified for the offline workflow.** It is not verified for Gemini-generated code, which hasn't been run.

## 7. Live checks (`windows-native/verification/live_checks.py`, 9/9)

The harness starts the same app the launcher serves, on 127.0.0.1:8000 with **temporary storage**. The native and historical databases were confirmed untouched afterwards.

| Check | Result |
|---|---|
| `/` and `/api/v1` redirect to `/docs`; Swagger loads; health shows provider offline, sandbox available, orchestration available, `gemini_configured=false`; bare `/health` is 404 | PASS |
| 25 OpenAPI operations across 21 paths; CORS preflight allowed for `http://localhost:5173` on every operation; `http://127.0.0.1:5173` rejected | PASS |
| Offline Adam: 14 executed and passed, 1 skipped (torch absent), 6 supported, experiments completed, ZIP OK | PASS |
| Offline focal loss: 12/12, 5 supported, 1 consistent comparison | PASS |
| Offline scaled dot-product attention: 12/12, 5 supported, 1 consistent comparison | PASS |
| Cancel, resume and SSE replay | PASS |
| Hard-kill crash recovery and leftover cleanup | PASS |
| Persistent LLM cache: written by one process, read by another | PASS |
| No sandbox containers or volumes left | PASS |

## 8. Remaining blockers and limitations

1. **Genuine Gemini testing has not been done**, on purpose. Agent autonomy on unseen papers, model-written tests and repairs, the live independent reviewer, the Gemini A/B/C benchmark and the ablation are unverified.
2. **Browser integration is untested.** No frontend source is in this workspace. The HTTP contract, CORS and SSE are verified from a Python client.
3. **Clean-machine install is untested.** The `requirements.windows.lock.txt` venv route hasn't been run on a fresh PC.
4. The **symlink-escape** unit test skips on this account.
5. **Budgets** are enforced between steps; a model call in flight can overshoot. Cancellation is cooperative.
6. **Output collection** reads the whole Docker tar stream before checking the 5 MiB per-member cap, and the writable volume has no aggregate size cap. Keep the service on loopback.
7. The **per-project lock** is in-process; the database index is the cross-process guarantee. Run one Uvicorn worker, which is the launcher default. The async upload handlers hold the lock briefly without awaiting.
8. **Sandbox image tag** `reproforge-sandbox:latest` is mutable; reports record the digest.
9. **On first start after this change**, the native database `windows-native/backend/storage/reproforge.db` migrates from 0001 to 0002. It currently has 1 project and 0 runs, so nothing is altered.
10. Equation extraction coverage and scientific accuracy on real papers have not changed.

## 9. Readiness

Using the same 25-item engineering rubric as `BACKEND_REMAINING_WORK.md` §J (1 = direct end-to-end evidence within scope, 0.5 = partial or controlled substitute, 0 = absent):

- **Moved to verified (4):** dataset handling, deterministic claim verification, Docker-backed cancellation and resume, Docker isolation.
- **Still partial (7):** equations, four-agent autonomy, independent test review, actual code repair (scripted only), experimentation and assumptions (scripted designs), budget enforcement (in-flight overshoot), release packaging (no clean install).
- **Still missing (1):** genuine post-migration model benchmark.

**(17 + 7 × 0.5 + 0) / 25 = 82%**, up from 74%. This is an engineering estimate, not a judging score.

## 10. Exact Windows commands

From the project root in PowerShell, with Docker Desktop running:

```powershell
Set-Location .\windows-native
docker version
docker image inspect reproforge-sandbox:latest --format '{{.Id}}'
.\Start-ReproForge.cmd --check      # dependency closure and imports
.\Start-ReproForge.cmd --smoke      # temporary HTTP server, partial-result probe
.\Verify-ReproForge.cmd             # full offline suite, timestamped report in verification\reports\
py -3.13 -I -S -B verification\live_checks.py   # live HTTP + Docker checks on port 8000, temporary storage
.\Start-ReproForge.cmd              # start the backend for the frontend (port 8000)
```

`Verify-ReproForge.cmd` can also be double-clicked. Stop any server on port 8000 before running `live_checks.py` or `--smoke`.

## 11. Files changed

**Application** (`windows-native/backend/app/`): `services/experiment_runner.py`, `agents/verification.py`, `services/failure_diagnosis.py`, `services/assumption_registry.py`, `services/report_generator.py` (new summary fields `experiments_with_usable_measurements` and `comparisons`, plus limitation lines; no field removed), `config.py`, `security/upload_validation.py`, `api/v1/uploads.py`, `api/v1/runs.py`, `api/v1/projects.py`, `api/project_lock.py` (new), `schemas/project.py`, `models/run.py`, `services/sandbox.py`, `main.py`.

**Migration:** `windows-native/backend/migrations/versions/0002_one_active_run_per_project.py` (new).

**Tests:** the four new files in §5; `tests/unit/test_science_units.py` (one test rewritten); `tests/security/test_sandbox_isolation.py` (+4).

**Verification tooling** (new): `windows-native/Verify-ReproForge.cmd`, and in `windows-native/verification/`: `summarize_junit.py`, `pytest_subset.py`, `run_script.py`, `serve_temp.py`, `live_checks.py`, `cache_probe.py`, `reevaluate_history.py`, `verify_migration_0002.py`, `inspect_native_db.py`.

**Unchanged:** the launcher `run_windows.py` and `Start-ReproForge.cmd`, the sandbox `Dockerfile` and `runner.py`, `execution_policy.py`, the dependency lock, all historical results, backups and the rollback ZIP. LangGraph and meteorjson were not reintroduced. No frontend file was touched.
