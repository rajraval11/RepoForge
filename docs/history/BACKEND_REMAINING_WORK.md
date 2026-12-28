# ReproForge AI · PS15 backend audit

> **Superseded by the 25 December final report.** This file is the historical backend audit. Current status, test counts, remaining work and the completion estimate are in [FINAL_VERIFICATION_REPORT.md](../FINAL_VERIFICATION_REPORT.md).

> Historical report. Paths refer to the original testing layout. The [Windows guide](../../windows-native/README.md) lists the current locations for saved runs and verification evidence.

**24 December 2026 | Windows native implementation | Offline verification**

> **BACKEND FROZEN, 24 December 2026, after the final reliability pass.** See [GEMINI_VALIDATION_REPORT.md](GEMINI_VALIDATION_REPORT.md) §8.
> - **Root causes of the 18 incomplete runs:** 13 were defects in Gemini-written tests or harness (PyTorch dependencies 4, invalid inputs/assertions 5, broken model conftest 2, syntax 2), plus 2 repair-loop disputes, 2 provider 503 failures and 1 unparseable experiment pair.
> - **Fixes:** the verification agent now receives the exact libraries detected in the sandbox image. Imports of missing libraries are caught before tests are frozen. `tests/conftest.py` is framework-owned. Invalid tests (missing library, ragged inputs, reviewer-rewritten tests that still fail unconfirmed) make claims `inconclusive`, never contradicted.
> - **Live verification (2 attempts):** focal loss `run-79127e5944fe` **completed** (5/5, 3/3 supported; torch import caught before freezing). LayerNorm `run-7590fcd36eec` partial: a defective rewritten test led to the last verdict fix.
> - **Totals:** 22 Gemini workflow runs (3 completed), 239,092 tokens, no 429. Suite **258 passed, 1 skipped, 0 failed of 259**.
> - **Readiness stays at 90%.** Autonomy is still partial (3 of 22 live runs completed).
> - No further backend changes are planned; frontend instructions are in [FRONTEND_INTEGRATION.md](../FRONTEND_INTEGRATION.md).
>
> **Update, 24 December 2026, after genuine Gemini validation.** See [GEMINI_VALIDATION_REPORT.md](GEMINI_VALIDATION_REPORT.md).
> - **Live Gemini:** 20 workflow runs, 208,739 tokens, no quota errors. Adam and attention completed with all claims supported. Held-out LayerNorm and focal loss ended partial on defects in Gemini-written tests.
> - **Probes:** the reviewer fixed a deliberately invalid test (positive and negative controls in Docker); evidence-only repair fixed an injected mutant (7/7); the cache gave 0-token hits across processes.
> - **Benchmark:** A, B and C each scored 24/24 with the interface supplied; C used 6.6× the tokens. The ablation was skipped because of the ceiling effect.
> - **Fixes:** seven scientific-integrity bugs exposed by live output, including a test-tuning repair and false contradictions from torch import failures, plus bounded output collection and budget reservation.
> - **Suite:** 247 passed, 1 skipped, 0 failed of 248. Live HTTP checks 9/9.
> - **Readiness by the §J rubric:** **(20 + 5 × 0.5) / 25 = 90%**.
>   - Newly verified: independent test review, actual code repair, budget enforcement.
>   - Partial: four-agent autonomy (works end to end, but only 2 of 20 live runs completed), genuine benchmark (single attempt, ceiling effect), equations, experiments and assumptions (sensitivity studies only), release packaging (no clean-machine install).
>   - This is engineering readiness, not a live success rate.
>
> **Update, 24 December 2026, after the offline fix pass.** See [OFFLINE_VERIFICATION_REPORT.md](OFFLINE_VERIFICATION_REPORT.md). The P0 verdict defect, the P1 dataset defects and the P2 run-consistency defects in §E are fixed, with regression tests. Live HTTP verification found and fixed two more bugs: a 201 returned before the project's commit was visible, and sandbox leftovers after a crash. With Docker Desktop running, the full suite gives **229 passed, 1 skipped (symlink), 0 failed out of 230**, and all Docker tests executed. Live checks give 9/9. Readiness is **82%** by the §J rubric. Genuine Gemini testing is still pending and was deliberately not started. Sections below this note keep their original wording as the earlier audit record. Where they conflict, the update note and the report take precedence.

**Ready for frontend integration. Ready for genuine Gemini testing when authorized.** The engineering checks below originally gave 74% readiness. No new model requests were made.

The active code is in `windows-native/backend`. All source paths below start there unless identified as project-root paths. Verification used temporary SQLite stores and copies of historical evidence. An offline project named “Offline audit – Adam – 23 Dec 2026” was created through the desktop API. The session ended after selecting the benchmark PDF, before submitting that upload or starting a run. That empty project was left in place. No existing project was deleted.

## A. Completed and verified within the stated scope

- **Windows and persistence.** The launcher checked all 73 pins under Windows CPython 3.13.12 x64 using the MySQL Workbench interpreter and a temporary package profile. Dependency traversal including Windows markers and Uvicorn extras found 73 required pins, no missing packages and no extras. Startup rejects the retired imports. The original private environment still contains the old packages for rollback. Alembic upgrade, model comparison, downgrade and re-upgrade passed with no drift on a disposable database.
- **HTTP.** A new server bound to port 8000 after it became available. The real network smoke test uploaded held-out LayerNorm, returned the expected unsupported offline partial result, saved four workflow steps, streamed and replayed events, and downloaded a valid ZIP with no fabricated tests. The default launcher uses one Uvicorn worker.
- **Workflow mechanics.** The 15-node dispatcher in `app/orchestration/graph.py` and `transitions.py` calls Understanding, Verification, Implementation and Experimentation. Tests are drafted before source generation. The implementation agent can request a separate test review. Prioritized experiments, bounded repairs, early exits, and the 80-step guard are present. The controlled Adam fixture took one repair and exercised three scripts through synthetic sandbox responses. It returned six claims, 15 test records, four experiment records, three assumptions, a 43-node graph, eight latest files and nine versions. These numbers establish routing and serialization only.
- **Recovery and delivery.** Native tests covered cancellation at a safe point, resume without repeat generation, interrupted-worker recovery, mismatched checkpoint rejection, budget exhaustion, immutable version history, HTML/JSON output, ZIP integrity and SSE cursors. A separate process retrieved a synthetic disk cache entry. Mocked client tests covered corrupt entries, retries, token telemetry, quota stop and redaction. Four historical downloads matched their saved test records after cleanup.

## B. Implemented, awaiting direct verification

- The desktop health endpoint saw the Docker image. The native runner, mutations, controlled experiments and generated code need a fresh container-backed pass. Mocked sandbox responses cannot establish algorithm accuracy, timings or runtime isolation.
- The Gemini client, prompt templates, structured schemas, reviewer, response cache and benchmark scripts remain. The active database had no completed native Gemini runs. The old provider logs cannot verify the migrated workflow or current model access.
- Native checkpoints use `workflow_checkpoint/current` with provider, model, step, next node and state. A genuine Docker interruption and resume still needs rehearsal. External calls and file writes can repeat after a mid-step crash. Old graph checkpoints cannot be resumed natively.
- The clean installation instructions use a dedicated Windows Python 3.13 environment with the full Windows lock and pip check. That separate installation on a fresh machine was not tested.

## C. Partial coverage against PS15

These are the eight criteria supplied for this review. No external judging weights were assumed.

| Criterion | Evidence and limitation |
|---|---|
| Algorithmic correctness | Historical short-paper Adam and held-out LayerNorm succeeded. Attention failed two assertions. Focal loss produced no usable test pass. No native Gemini replication. |
| Unit test pass rate | 68 unit passes out of 69 collected, one skip. Across suites 98/123 passed, 25 skipped and zero failures. Generated research tests have a different denominator. |
| Fidelity to methodology | PyMuPDF extracts text, tables and page evidence. Understanding checks claim excerpts and equation references. Short benchmark PDFs are synthetic summaries. No verified full training, original-data replication or general OCR. |
| Reproducibility | SQLite, seeds, source history, frozen test hashes, environment records, reports and ZIPs exist. Current package replay is test-only. Uploaded datasets are not bundled and the sandbox tag is mutable. |
| Code and documentation | Separated agents, schemas and policy modules, a tested native launcher and shared API guides. A new installation, Git publication contents and some untyped responses need checking. |
| Autonomous implementation | Independent test generation, code, diagnosis, amendment, review and bounded repair are routed. The offline provider contains authored implementations for three algorithms. New-paper autonomy needs a live model. |
| Experimental comparison | Strategies vary parameters and aggregate seed means, dispersion and tolerance. The archived Adam experiments were sensitivity studies. No validated reproduction of the original published training result. See E for the empty-metric defect. |
| Missing details | Assumptions record alternatives, risk, uncertainty and observed impact. Risk prioritizes experiments. Budget-limited designs can be skipped. The model's choices on unseen papers have not been validated. |

The deterministic equation candidate and SymPy checks gave the following counts. These measure the parser alone, without LLM assistance or a labeled recall denominator.

| PDF | Pages | Candidate lines | Parsed equalities |
|---|---:|---:|---:|
| Adam summary | 2 | 5 | 5 |
| Focal loss | 2 | 1 | 0 |
| Attention | 2 | 0 | 0 |
| LayerNorm | 1 | 3 | 1 |
| Adam arXiv paper | 15 | 31 | 1 |

## D. Missing deliverables

No frontend source or launch manifest, fresh native Gemini evidence bundle, genuine Gemini A/B/C result, saved ablation result, or Git history was present in this workspace. The scripts for evaluation and ablation do exist. No mandatory route from the supplied frontend contract is missing. A frontend implementation may exist elsewhere.

### Scientific evidence ledger

Historical model records come from project-root `backend/logs`, `backend/storage`, `backend/demo_output` and `backend/benchmarks/results`. The four demo archives passed CRC checks. Historical run IDs and providers were cross-checked against a copy of SQLite with its WAL where available.

| Historical input | Evidence | Recorded tokens | Result |
|---|---|---:|---|
| Adam attempts 1 and 2 | gemini_adam_run.txt and gemini_adam_run2.txt | 12,302 + 14,720 | Partial |
| Adam attempt 3 | gemini_adam_run3.txt | 20,055 | 5/5 tests, two experiments |
| Adam demo | run-98e1e69a3fac | 13,179 | 6/6 tests, one repair, five supported claims, two sensitivity experiments, mutation score 7/12 |
| LayerNorm attempts 1 and 2 | gemini_layernorm_run1.txt and gemini_layernorm_run2.txt | 12,698 + 7,726 | Partial then 7/7 on held-out summary, one experiment |
| Focal loss | run-7dbfd575c7e9 | 8,721 | One module skip, seven errors, no executed assertions. Four archived contradictions invalid. |
| Focal loss retry | run-a529d28a6bbe | 3,087 | Invalid generated test syntax, zero tests, four untested claims. One cache hit saved 2,424 prior tokens. |
| Scaled dot-product attention | run-5d0e70a16d74 | 12,019 | 4/6 passed. Scaling and extreme magnitudes failed after two repairs and one review. |

The nine distinct run records total **104,507 reported tokens**. Adam decreased by 6,876 tokens (34.3%) across different runs. This does not isolate causation. The separate historical `gemini_compat.json` records model `gemini-3.5-flash-lite`, successful connectivity, seven schemas and 8,505 prompt plus 6,287 output tokens with one failed attempt. These records are not billing statements. The separate context measurement shows a 15-page prompt reduction from 15,226 to 4,353 tokens. **New Gemini calls and tokens during this work were both zero.**

The saved scripted A/B/C experiment compared one prompt, implementation-based debugging and the full workflow. All scored 24/24 clean. With injected faults A and B scored 18/24 each and C scored 24/24. Detection among 20 reference-detectable seeded bugs was 0, 1 and 20 respectively. These were developer-authored fixtures with zero model tokens. The deliberately invalid square assertion was checked with a simulated reviewer only. A live reviewer still needs both a correct and a deliberately wrong implementation as controls.

## E. Known bugs and technical limitations

**Status, 24 December:** items 1–3 are **fixed and regression-tested**. Item 4 remains open. Two further bugs found by live verification were also fixed (project commit visibility over real HTTP, crash leftovers in Docker). Details are in [OFFLINE_VERIFICATION_REPORT.md](OFFLINE_VERIFICATION_REPORT.md) §3. The original descriptions follow.

1. **P0 scientific verdict.** A controlled experiment with zero rows, a declared reported metric and `comparison_valid=true` returned “no finite values were produced for the primary metric”. With no executed tests, `VerificationAgent.compute_verdicts` still returned `supported`. The comparator accepts the experiment and treats absence of disagreement as support. Require finite observed and reported values for the same metric and an actual comparison. Add empty, wrong-key, nonfinite and skipped-only cases. Replaying the old focal records through the current rules did correctly yield four `inconclusive` verdicts. This does not resolve the separate empty-experiment defect.
2. **P1 dataset mismatch.** CSV, JSON, NPY and NPZ uploads returned 201. A 5,600,000-byte CSV was accepted under the 20 MiB upload ceiling and rejected by the 5 MiB aggregate sandbox input check. Reject unusable payloads early, including source overhead, without widening the sandbox limit. A six-byte NPY header also passed. Validate array structures without loading pickled objects. The experiment designer receives an availability flag and the runner supplies data files. Dataset use is not guaranteed.
3. **P2 run consistency.** Project input replacement is allowed during execution. Resume checks the same run's worker, without checking another active run in that project. The check-then-create logic lacks an atomic project lock. Protect inputs and add concurrency tests. Whitespace-only names were accepted as empty after stripping.
4. **P2 budgets and output.** Runtime and token checks act at boundaries. In-flight requests can overshoot. Cancellation is cooperative. The output collector joins the whole Docker tar stream before checking 5 MiB per member. The writable volume has no explicit aggregate size cap. Bound collection and workspace usage before accepting untrusted public traffic. Keep this unauthenticated service on loopback.

## F. Environment blockers and test reconciliation

**Status, 24 December:** the 24 Docker skips were not a code or permission problem. Docker Desktop was not running: no processes, the service and the `docker-desktop` distro stopped, and no engine pipe. After a normal start, every Docker test executed and passed in this session. Isolation now also has runtime cgroup, capability, noexec and crash-cleanup checks (16 tests).

| Evidence | Passed | Skipped | Failed |
|---|---:|---:|---:|
| Unchanged code with Docker running, `verification/baseline-before-fixes.txt` | 122 | 1 | 0 |
| After fixes, `windows-native/verification/reports/20261224-152937/` (230 collected) | 229 | 1 | 0 |

The original analysis follows.

The desktop health check reported `offline`, orchestration available, Gemini unconfigured and Docker image `reproforge-sandbox:latest` available. That check pings the daemon and looks up the image. In the managed shell the desktop-linux pipe first denied access and later was absent. The SDK readiness gate therefore skipped 24 tests. Do not change security permissions. Repeat the default offline suite in a normal authorized Docker Desktop session.

Inspection of `app/security/execution_policy.py`, `app/services/sandbox.py`, test and experiment runners, the Dockerfile and replay utility found no host fallback for generated source. The launcher and policy use UID/GID 10001, network none, read-only root, all capabilities dropped, no privilege escalation, no host bind mounts or credential forwarding, a fresh named volume, 512 MiB memory with equal swap limit, one CPU, 128 PIDs, 64 MiB noexec/nosuid temporary space and a 90-second maximum container timeout. Cleanup runs in a finally block. Runtime enforcement remains unverified here.

| Evidence | Passed | Skipped | Failed |
|---|---:|---:|---:|
| Original verification XML, now backend/reports/legacy-2026-12-23.xml | 89 | 28 | 0 |
| windows-native/offline-tests.xml before redirect regression | 97 | 25 | 0 |
| backend/reports/native-2026-12-24.xml | 98 | 25 | 0 |
| Post-cleanup launcher rerun, 10.64 seconds | 98 | 25 | 0 |

Passes comprise 68 unit, 14 API security, two frontend contract, six local API, five controlled workflow and three pipeline tests. The extra pass since migration is `test_base_urls_open_api_docs`. The earlier claims of 92/1 and 14 successful adversarial Docker checks cannot be substantiated by these files. API security passes are distinct from sandbox tests.

Every skip is listed below without its common `test_` prefix. For all Docker rows the same resolution applies. Verify daemon and image access in an authorized desktop session, run the full offline suite, and retain its output. P0 means core execution must be proven, P1 means required before submission, P2 means important and P3 optional.

| Suite and skipped cases | Product consequence | Priority |
|---|---|---|
| Frontend · project_and_run_shapes, artifact_shapes, download_is_a_valid_zip_with_actual_results | Completed focal-loss payload and binary parity need a real Docker job | P1 |
| Pipeline · full_pipeline_with_fault_injection_repairs_and_verifies, clean_run_needs_no_repair_and_is_reproducible | No fresh clean and faulty end-to-end proof | P0 |
| Pipeline · numerical_instability_is_diagnosed_distinctly, repair_budget_zero_ends_partial_and_keeps_failure_evidence, experiment_budget_is_enforced_and_unrun_designs_are_recorded | Real failure classification and budget outcomes unproven | P1 |
| Pipeline · cancel_then_resume_from_checkpoint, sse_stream_is_replayable_and_resumable | In-flight Docker recovery and streaming unproven | P1 |
| Pipeline · only_one_active_run_per_project, delete_project_removes_everything | Concurrent run and cleanup behavior not exercised with Docker | P1 |
| Isolation · runs_as_non_root_without_host_secrets, network_is_disabled, root_filesystem_is_read_only_but_workdir_and_tmp_are_writable, runner_code_cannot_be_modified_by_untrusted_code, no_docker_socket_or_host_mounts_visible | Privilege, secrets, networking and filesystem guarantees require runtime evidence | P0 |
| Isolation · infinite_loop_is_killed_by_timeout_and_container_removed, memory_bomb_is_contained, fork_bomb_is_limited_by_pids_limit, output_flood_is_capped | Resource controls have no fresh stress-test result | P0 |
| Isolation · each_execution_is_isolated_and_cleaned_up, path_traversal_in_sandbox_input_is_rejected, unknown_runner_mode_is_rejected | Job separation, path and runner defenses unproven in Docker | P0 |
| Unit · safe_join_blocks_symlink_escape | Windows denied symlink creation. Run in a permitted CI environment with symlink support. No need to loosen device security. | P2 |

## G. Frontend integration

Connect from `http://localhost:5173` to `http://localhost:8000/api/v1`. All 25 method/path combinations across 21 paths passed CORS preflight with the expected origin. The distinct origin `http://127.0.0.1:5173` returned 400. The live desktop listener initially returned the reported NOT_FOUND at `/` while `/docs` and `/api/v1/health` worked. A simultaneous smoke start failed with Windows 10048. The current source redirected `/`, `/api/v1` and its trailing-slash variant to Swagger successfully. Bare `/health` and unknown paths still correctly return 404. An older listener is plausible, but its source version was not identified. Use a single native server and the explicit docs URL.

Before archival, the original and native OpenAPI JSON serialized with sorted keys had identical SHA-256 `803a9f3edda79e8321b2982fd21f8b1ab3378a066d8a4b86751d3c40910f789f`. No required path or renamed schema field was found. No frontend source was available to check the developer's actual requests. Paths here use p for project ID and r for run ID.

| Method and relative path | Contract and verification boundary |
|---|---|
| GET /health | Provider, sandbox, orchestration and configuration flags. Untyped JSON. |
| GET, POST /projects · GET, DELETE /projects/{p} | Project list, create with name and optional objective, retrieve, delete with 204. Active-run cleanup test pending. |
| POST, GET /projects/{p}/paper | Multipart field file. JSON extraction or original PDF with format=pdf. GET response untyped. PDF round-trip passed. |
| POST /projects/{p}/dataset | Multipart file. Returns Project without dataset_filename. GET paper JSON exposes that name. |
| GET /projects/{p}/extraction | Untyped JSON including latest claims. Controlled run returned 200. Early 404 is expected. |
| POST, GET /projects/{p}/runs · GET /runs/{r} | Optional max_runtime_seconds, max_repair_iterations, max_experiments, max_tokens and objective. Poll status even after 201. |
| POST /runs/{r}/cancel and /resume | Same run ID. Failed or cancelled jobs only for resume. Controlled transitions verified. |
| GET /runs/{r}/events | SSE id and JSON data. Use onmessage, Last-Event-ID or after. Untyped in OpenAPI. Both completed and partial emit run_completed. |
| GET /runs/{r}/claims, /graph, /tests, /experiments, /assumptions | Controlled Adam field sets matched the contract. Preserve null and skipped evidence. Full focal fixture pending. |
| GET /runs/{r}/files, /file, /versions | Untyped lists and text content. Provide path and optional integer version. Controlled Adam version 1 fetched. |
| GET /runs/{r}/report and /download | JSON or format=html. Download as binary ZIP. OpenAPI leaves the download untyped. Failed/cancelled runs may have no ZIP. |

Eight untyped GET responses limit generated clients. Use [API examples](../API_DOCUMENTATION.md) and [frontend guidance](../FRONTEND_INTEGRATION.md). Treat an empty list, a pending report and an unknown run differently.

## H–I. Prioritized work and estimated effort

The table is a work plan for one developer. Estimates include verification. Rows are not additive with the later checklist. Docker availability, model quota, permission delays and frontend implementation time are excluded.

| Feature | Implementation status | Verification evidence | Remaining work | Priority | Estimated time |
|---|---|---|---|---|---|
| Sandbox and Docker workflow | Implemented, runtime unverified | 24 gated tests | Run all and resolve environment issues, preserve isolation | P0 | 1–2 h |
| Evidence correctness | Partial | Empty rows falsely supported | Correct verdict and add regression cases | P0 | 1–2 h |
| Data acceptance | Partial | Oversize and invalid NPY probes | Align input validation and test data use | P1 | 1–2 h |
| Four agents and independent review | Implemented, live unverified | Historical logs and controlled tests | Validate a native live run, held-out behavior, cache and square controls | P1 | 1–2 h |
| Focal loss and attention | Partial | Historical failures | Investigate, rerun safely, document residual failures | P1 | 2–4 h |
| Benchmark and comparison | Scripted only | Offline A/B/C JSON | Small live comparison or explicitly limit claims if quota unavailable | P1 | 1–2 h |
| Frontend integration | API ready | CORS, schema parity and fixtures | Rehearse one complete browser flow and ZIP replay | P1 | 1–2 h |
| Windows delivery and demo | Local checks passed | README, launcher, archive rehearsal | Verify clean install, prepare Git contents, sanitize, rehearse | P1 | 1–2 h |
| Concurrent state and input integrity | Partial | Source inspection and blank-name probe | Protect project inputs and resume conflicts | P2 | 2–4 h |
| API typing and setup | Partial | Eight untyped GETs, symlink skip | Complete type coverage, symlink CI and origin guidance | P2 | 2–4 h |
| Equation coverage | Partial | Real Adam 1/31 candidates parsed | Validate against labeled equations, improve extraction | P2 | 3–6 h |
| Resource hardening | Partial | Archive buffering and usage accounting | Bound aggregate output and check budget overrun behavior | P2 | 2–4 h |
| Ablation | Script only | No output | Run controlled variants if warranted and quota permits | P3 | 1–3 h |

**P0 and P1 total 9–18 focused hours.** Allow more time for unexpected model or Docker failures. A read-only historical demo is available now. A genuine model-backed demo remains conditional on live results.

## J. Evidence-based completion

**Status, 24 December:** dataset handling, deterministic claim verification, Docker-backed cancellation/resume and Docker isolation moved from partial to verified. The rubric now gives **(17 + 7 × 0.5 + 0) / 25 = 82%**. The original calculation follows.

This is an engineering readiness estimate, not an official score. Each of 25 equally weighted checks earns 1 for direct end-to-end evidence within its named scope, 0.5 for a partial result or controlled substitute and 0 for absent proof. No skipped test earns credit.

- **13 verified** — native startup, dependency closure, HTTP route parity, CORS, PDF round-trip, text extraction, migrations, native cursor persistence, source history, SSE replay, report rendering, ZIP delivery, disk cache persistence.
- **11 partial** — dataset handling, equations, claim verification, four-agent autonomy, independent test review, actual code repair, experimentation and assumptions, Docker-backed cancellation/resume, budget enforcement, Docker isolation, release packaging.
- **1 missing** — genuine post-migration model benchmark.

**(13 + 11 × 0.5 + 0) / 25 = 74%.** Passing 98 tests out of 123 collected is 79.7% coverage of the collected cases by passes. That percentage does not measure research correctness.

## K. Exact next steps

**Status, 24 December.** Steps 1–3 below are done for offline execution. What remains, in order:

1. Rehearse one browser flow from the real frontend on port 5173: upload, run, SSE, cancel/resume, report and ZIP.
2. When authorized, run genuine Gemini testing (`windows-native/backend/scripts/verify_gemini.py`) with isolated storage, and stop at the first quota signal.
3. Run the clean-machine install from `windows-native/README.md`.
4. P2 hardening: bounded output collection and workspace size, in-flight budget overshoot, symlink test in CI.

Re-run `windows-native\Verify-ReproForge.cmd` after any change. The original steps follow.

1. In the project root, stop any previous server normally. Open Docker Desktop and run the following from an authorized PowerShell session. Keep any failing or skipped cases visible.

```powershell
Set-Location .\windows-native
docker version
docker image inspect reproforge-sandbox:latest --format '{{.Id}}'
.\Start-ReproForge.cmd --check
.\Start-ReproForge.cmd --smoke
.\Start-ReproForge.cmd --test
```

2. Only if the image is absent, build the existing Dockerfile with `docker build -t reproforge-sandbox:latest .\backend\sandbox` and repeat the suite. Require the 12 isolation checks and end-to-end Docker checks to run. No host fallback.
3. Correct the verdict and input defects first, then rerun the offline checks. Launch `.\Start-ReproForge.cmd`. Check health, upload the bundled Adam PDF and rehearse cancel, resume, SSE reconnect, claim and version inspection, report and ZIP through the actual client.
4. When separately authorized for free-tier model use, confirm model availability and remaining quota. Use isolated storage, verify positive and negative controls, and keep run IDs, input hashes, tokens, errors, cache status and raw comparisons. Stop at quota limits. Label any offline fallback explicitly.
5. Use [Windows setup](../../windows-native/README.md) on a clean machine. Publish a reviewed source selection only. The project root was not a Git repository. The active-file pattern scan found no matching Google key, GitHub token or private-key header. It cannot certify private state or remote history. Exclude private settings, environments, storage, logs, dated private reports and rollback ZIP. Review sample PDFs, evidence and machine identifiers before publishing. The historical WSL setup and old verification report remain available in the local rollback ZIP.
