# ReproForge AI | Final verification report | 28 December 2026

## Submission check on 28 December

The public application revision reviewed was `3fb4ce0`. The submission cleanup updated documentation, the sample configuration, test fixtures and inspection tools. The runtime and frontend implementation are unchanged by this cleanup.

| Check | Result and scope |
|---|---|
| Backend | 37 passed, zero skipped or failed across four focused test files. These checks covered numerical paper protocols, model-response validation and visitor access controls. |
| Frontend | 26 unit tests passed, zero skipped or failed. Sources matched the public revision. The production build had passed earlier for that same frontend, with a bundle-size warning. |
| Repository | All 78 local document and asset references resolved, including the demo PDFs. All 177 tracked Python files parsed successfully. |
| Docker and end-to-end execution | Windows denied access to the Docker engine pipe. No new container, browser journey or full Windows installation result is claimed. |
| Gemini | No new requests. The recorded component trials and the interrupted ablation retain their original outcomes. |

The focused check ran with Python 3.12.16 and preinstalled packages, outside the recommended Windows Python 3.13 installation. It used temporary storage, the offline provider, a blank API key and a sandbox stub reporting Docker unavailable. It allowed loopback only and blocked subprocesses. The four files under `windows-native/backend/tests` were `unit/test_paper_protocol.py`, `unit/test_llm_checks.py`, `integration/test_paper_protocol.py` and `integration/test_public_access.py`. The gateway now lives in the test fixtures and uses a reserved test domain. Its five tests exercise session isolation, usage limits, retries and quota handling with no public service.

For a full rerun on Windows, use the [checkout instructions](../README.md#verify-a-checkout). Older counts below apply to their respective revisions. The [archived reports](history/README.md) preserve the original observations.

## Previous verification record

**26 December 2026 update** — Stage 3 stopped during testing. The checkpoint is available and the recovery path passed offline checks. No live ablation result exists. The earlier 337-test Docker result predates the recovery changes. The [recorded demo](DEMO_EVIDENCE.html) works independently of Docker.

### Submission check on 26 December

- **Backend** — 307 passed, 37 skipped, zero failures across two runs covering 344 tests. Unit tests accounted for 181 passes and 2 skips. Integration and security tests accounted for 126 passes and 35 skips. Docker was unavailable for 36 checks. Windows denied both symlink and junction creation for one check. These skips provide no new security evidence. The Gemini schema unit tests now use a network-rejecting HTTP transport. The HTTP visibility test uses a local loopback client. Its first run failed during setup. The successful rerun used a temporary bootstrap to supply the bundled Python 3.13 runtime’s SSL DLL directory to the original server. All 40 project, PDF and dataset cycles passed. Standard Windows launcher startup was not retested.
- **Frontend** — 23 of 23 unit tests passed. TypeScript and the production build passed. The 3D example still triggers a bundle size warning. The earlier full browser journey was not repeated.
- **Gemini** — No new requests. The ledger, database, live log and chain log retained their original hashes during the check. Stage 3 has no scores.
- **Demo provenance** — The recorded page uses the five Stage 1 run IDs below and both Stage 2 summaries. All 13 quoted excerpts matched the stated pages in the original papers. Four bundled PDFs matched the recorded uploads byte for byte. The distance-attention PDF has a different document ID and identical extracted text on both pages.
- **Environment** — The Docker engine pipe was absent after a Docker Desktop startup timeout. The network allowlist in this session also excludes the Gemini API. A new live run needs both services. The recorded demo requires neither.

**Evidence labels used throughout**

| Label | Meaning |
|---|---|
| **Verified** | Re-run on 25 December 2026 on this PC (Windows 11, Python 3.13, Node 24.15, Docker Desktop 29.9.3) with real Docker execution, after the final reliability changes. |
| **Offline** | The scripted reference provider (not an LLM) generated the code and tests; everything after generation is real. |
| **Genuine Gemini** | Real `gemini-3.5-flash-lite` generations executed in Docker: 24 December (historical), and 25 December under the budgeted plan (stages 1 and 2, user-approved, free tier). |
| **Illustrative** | The three prewritten "Interactive examples" in the UI. No run, no evidence. |

---

## What changed in the final reliability phase

| # | Item | Result |
|---|---|---|
| 1 | PDF math normalization | Real 15-page arXiv Adam paper: **0 → 5 of 5 equations** (page 2, verbatim), **3 → 4 claims**, all supported by executed tests. Synthetic papers unchanged. |
| 2 | Experiment-script syntax correction | One bounded correction per rejected script, before pre-registration; same policy scan; costs tokens only, never extra sandbox runs. |
| 3 | Second independent review | A reviewer-amended test that still fails gets one second review before more code repair; confirm, correct again, or keep it out of the verdict. |
| 4 | Generated-test reliability | Static check of API keywords against the **pinned sandbox versions** (verified inside the image); shape-mismatch failures go to review before code repair. |
| 5 | ViewBoundary remount | Keyed by run, not by screen. Browser test: **5 SSE reconnections → 0** when switching 5 screens during a live run. |
| 6 | Hard benchmark | 4 deliberately non-textbook tasks, hidden reference suites, validated in Docker: faithful **8/8**, textbook **4/8** on every task. |
| + | Offline honesty bug found by item 6 | The scripted provider would have run textbook Adam on a paper describing a different optimizer. It now refuses such papers. |
| + | Launcher bug found by item 9 | The one-click start never finished its readiness check (IPv6/IPv4 `localhost` mismatch). Fixed and verified end to end. |
| + | Gemini plan enforcement | Aggregate token budget enforced in code; the harness refuses every model call without the approved plan. |

## Live Gemini validation · 25 December 2026 (stages 1 and 2 of the budgeted plan; stage 3 interrupted)

Approved by the user: free tier only, never enable billing. All 9 planned steps ran once each under the enforced ledger, with **no 429, no 503 and 0 failed API attempts**. Model: `models/gemini-3.5-flash-lite` (supports `generateContent` and `countTokens`). Evidence: `plan-ledger.jsonl`, `live.jsonl` and `plan-results-20261225.json` in the private evidence folder.

**Stage 1: genuine reproductions, no interface contract given**

| Paper | Run | Status | Cases (passed/failed/skipped) | Claims | Experiments | Repairs | Mutation | Tokens (prompt + output) | Time |
|---|---|---|---|---|---|---|---|---|---|
| Adam | `run-09419cf97b75` | **completed** | 7/0/0 | 3/3 supported | 2 completed | 0 | 75% | 11,587 (4,536 + 7,051) | 50 s |
| LayerNorm (held out) | `run-b6bd0f7bb0fe` | **completed** | 7/0/0 | 3/3 supported | 1 completed | 0 | 58% | 8,746 (3,979 + 4,767) | 41 s |
| Focal loss | `run-33fa27f64825` | **completed** | 10/0/0 | 3/3 supported | 1 completed | 0 | 67% | 13,212 (6,469 + 6,743) | 46 s |
| Attention | `run-e884f8439f55` | **partial** | 6/0/0 | 2/2 supported | 1 failed | 1 (experiment) | 100% | 9,045 (4,628 + 4,417) | 82 s |
| `hard_distance_attention` (unseen variant) | `run-46e1090236f7` | **completed** | 8/0/0 | 2/2 supported | 1 completed | 0 | 83% | 8,907 (3,792 + 5,115) | 55 s |
| Invalid-test review probe | — | passed | — | — | — | — | — | 984 (830 + 154) | — |

The table counts executed cases from the final SQLite `test_run` record for each run. **38 cases passed, zero failed and zero skipped.** The log also lists 34 distinct generated tests (6, 7, 7, 6 and 8 respectively). Adam produced 7 cases from 6 tests and focal loss produced 10 from 7. A test may cover several claims. Hidden reference checks are counted separately.

Notes on Stage 1:
- **4 of 5 reproductions completed**, against 3 of 22 historically. On focal loss, Gemini again wrote a `torch` import; the new pre-freeze check corrected it before freezing.
- **Attention ended partial** only because its single experiment script imported `torch`; the one runtime repair did not fix it.
- **The reviewer** rejected `square(3) == 6` with the correct reason (`square(3)` should be 9).
- **On the unseen variant paper**, Gemini implemented the temperature and the distance penalty correctly.
- **Hidden reference scores** in Stage 1 (Adam 1/8, LayerNorm 5/5, focal 2/8, attention 2/8, unseen 0/1) mainly reflect interface differences, because no contract was given: function names, return values and mask conventions differ. They are not a correctness score. The comparable correctness test is Stage 2.

**Stage 2: hard benchmark, identical contract for every condition**

| Task | A | B | C |
|---|---|---|---|
| `hard_srh_adam` | 8/8 · 1,805 tok | 8/8 · 1,757 tok | 8/8 · 14,525 tok · partial |
| `hard_centered_rms_norm` | 8/8 · 1,461 tok | 8/8 · 1,472 tok | 8/8 · 15,613 tok · partial |

All conditions passed every hidden test, trap tests included. **There was no correctness advantage for C, at about 9× the tokens.** Both C runs ended *partial* with one *partially supported* claim each, caused by C's **own defective tests**; the final code was correct in both. Details are in [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md) and §E.

**Actual token usage:** stage 1 used 52,481 (24,234 prompt + 28,247 output) and stage 2 used 36,633 (21,460 + 15,173). **The plan total is 89,114 tokens, 30% of the 300,000 aggregate cap.**

## Offline scientific reliability fixes (after Stage 2; no Gemini calls)

The four Stage-2 findings were fixed offline. Each fix has regression tests built from the exported historical runs (`backend/tests/fixtures/historical/run-6b931472cf80.json`, `run-b470e726baf9.json`, `run-e884f8439f55.json`, exported read-only by `verification/export_case.py`). Historical runs, scores and the evidence database were not modified. 0 Gemini tokens were used.

| # | Finding (historical run) | Fix | Proof |
|---|---|---|---|
| 1 | Test A failed in runs 1, 2 and 3 of `run-6b931472cf80`, but the failing sets were [A], [A, B], [A], so the exact-set rule never sent A to review. | `n_evaluate_tests` reviews any test that failed in **both** of the last two executions (after a repair) and was not yet reviewed. Only those tests are sent to the reviewer (`review_targets`). | Replaying the historical run records routes A, and only A, to review after run 2 and after run 3. A test that was already reviewed is not reviewed again. |
| 2 | Repair 1 replaced the paper's `beta2 ** (t / 2)` with the textbook `beta2 ** t` "to satisfy the expected ratio in the test suite". Signatures and defaults were unchanged, so the interface guard did not fire. | **Regression guard.** If a repair makes a previously passing independent test fail, with the frozen tests unchanged between the two runs, it contradicts paper-derived behaviour that was already confirmed. The pre-repair source is restored as a new recorded version (author `system`), the repair is marked `reverted`, and the tests re-run without an LLM call. The next repair is told which change was undone. A repair that breaks no passing test is kept. No regex or formula matching is involved. | **In Docker**, on the historical code: v2 makes `test_differential_vs_numpy_reference` fail, so it is reverted; the re-run fails only A. The historical repair 2 (textbook → paper formula) broke nothing and is kept. No revert happens if a test was amended between the runs, and each repair is reverted at most once. |
| 3 | The reviewer called `assert_allclose(out (4, 6), beta (6,))` faithful (`run-b470e726baf9`). Test A's first assertion, `np.isclose(np.sqrt(1 - 0.999), 0.70710678)`, can never pass. | **Objective test-defect analysis** (`app/services/test_audit.py`, static AST analysis, nothing executed). (a) *Constant assertion*: taint analysis from the names imported from `reproduction`, including arguments the implementation could modify in place. A failing assertion that uses no implementation-derived value fails for every implementation. (b) *Broadcast shape*: the expected value has the smaller shape, it broadcasts to the implementation's output, and every element agrees within the assertion's own tolerance. If the **implementation's** output is the smaller one, nothing is concluded, because that can be a real bug. Anything uncertain (star or dynamic imports, unreadable values) gives no finding. **Routing:** an objective defect goes to a recorded, justified amendment and never to a code repair or an LLM review. If an LLM reviewer still says "valid", the objective evidence overrides it: both reasons are recorded (`objective_override`), the test is amended, or, with no amendment budget left, it is excluded and its claims are *inconclusive*, never *contradicted*. | Both historical defects are detected: SRH line 22 is a constant assertion, and the RMS case is a broadcast shape defect. **In Docker**, the RMS run now goes to amendment, not review. Not excused: the implementation-dependent second assertion of A, the historical differential failure, arrays the implementation could modify, the mirrored shape case, broadcastable shapes with different values, unreadable values and dynamic imports. |
| 4 | The attention experiment imported `torch`; the runtime repair did not know the library list and kept `torch`. | Saved experiment scripts get the same sandbox check as generated tests, **before execution**: unavailable imports and invalid API keywords. Each offending script gets **one** bounded correction, saved as a new version (original hash recorded), under the same static policy scan. A script that is still unrunnable is recorded as *skipped* with the reason, not executed. The experimentation agent's design and repair prompts now list the exact sandbox libraries. Nothing is installed. | The historical torch script gets exactly one correction (prompt names `['torch']`, "BEFORE any execution"), and v1 stays on record. A failed correction is reported as not run. Valid scripts trigger no call. The repair prompt contains "NOT installed: torch". |

**End-to-end replay in the Docker sandbox** (`test_srh_history_replayed_in_the_sandbox`): historical v1 code and frozen tests → run 1 fails [A] → historical repair 1 → [A, B] → **reverted** → [A] → **objective defect → amendment** (a scripted correction of the expected ratio to `sqrt(1 / (1 + sqrt(beta2)))`, standing in for the model) → **all tests pass on the paper's formula**. Historically this run ended *partial* after two repairs.

### Why C used about 9× the tokens of a single prompt (measured, Stage 2)

| Call | SRH C (`run-6b931472cf80`) | RMS C (`run-b470e726baf9`) | Total | Share |
|---|---|---|---|---|
| `understand` (claims, equations, assumptions) | 2,429 | 1,975 | 4,404 | 15% |
| `generate_tests` (independent, frozen tests) | 4,316 | 3,120 | 7,436 | 25% |
| `fix_tests` (pre-freeze syntax correction) | — | 2,805 | 2,805 | 9% |
| `generate_code` | 1,898 | 1,257 | 3,155 | 10% |
| `review_test` + `repair_code` spent on **defective tests** (correct code) | 5,882 (2 repairs) | 6,456 (1 review + 2 repairs) | 12,338 | **41%** |
| **Total C** | **14,525** | **15,613** | **30,138** | |
| Single prompt A (same contract) | 1,805 | 1,461 | 3,266 | |

- **About 40% is intrinsic to independent verification.** Understanding and test generation are what make claims checkable. Removing them is condition B. Code generation alone costs about what A costs.
- **About 41% was waste caused by C's own defective tests**: review and repairs of code that was already correct. Fixes 1 to 3 target this directly. An objective defect now costs one amendment (measured `fix_tests` calls: 2,805 to 3,782 tokens) instead of a review plus two repairs (5,882 to 6,456). A formula-tuning repair is undone without any LLM call.
- **The Stage-1 attention run** spent 1,326 tokens on a runtime experiment repair that could not succeed. Fix 4 replaces it with one correction before execution.
- **The savings are estimates.** The repair loop's path depends on what the model writes. The Stage-3 C run measures the corrected system.

**Safe optimizations.** Implemented, because they are also correctness fixes: no repair or review on an objective test defect, an LLM-free revert, and the pre-execution experiment check. Identified but **not** implemented, because each reduces context and would need its own validation: sending only the defective test function to `fix_tests` (about 1 to 2k per amendment), and sending a diff instead of the full source plus requirements to later `repair_code` calls (about 1k per repair). **Not safe:** skipping independent test generation, the review or the mutation step, because that would remove the verification being measured.

### Stage 3 recovery, 26 December 2026

Stage 2's C row was produced by the pre-fix repair and review logic, so Stage 3 began with a **fresh full C run on the corrected code**. All three variants use the same model, the same interface contract and the same budgets, and each differs from full C in exactly one setting:

| Step | What runs | Cap |
|---|---|---|
| `benchc:hard_srh_adam` | full C, corrected code (`max_experiments=1`, 2 repairs), recorded as `bench:hard_srh_adam:C-rerun` so the Stage-2 row is never overwritten | 25,000 |
| `ablation:hard_srh_adam` | C without repair (`max_repair_iterations=0`, `max_experiments=1`; this was 2 experiments before, now aligned with C) and C without experiments | 50,000 |

The corrected baseline `run-d5f685405ccd` failed with `SANDBOX_UNAVAILABLE` before any test or experiment ran. The failure remains in the ledger. Three successful requests consumed 8,885 tokens. The workflow checkpoint points to `run_tests` after five steps. The original PDF, two source files and two frozen test files matched their recorded hashes. Neither variant started.

**Recovery check.** This execution environment denied access to Docker Desktop's named pipe. The launcher exited before a new reservation or model request. A temporary database copy and a stub transport verified the checkpoint, the additional 16,115-token client budget, and the transition to sandbox testing without regenerating code. A separate simulated success exercised the two variant configurations. Neither exercise provides scientific scores. The original database, live log, ledger and chain log kept their pre-check hashes.

The targeted offline run passed all 24 budget and LLM checks. The wider unit run returned 174 passed, 7 failed and 2 skipped. The seven Gemini schema tests failed during SDK initialization because the session's SOCKS proxy requires `socksio`. No model request was made. Full Docker and browser suites were not repeated for this change.

**Submission decision.** The separate recovery launcher is retired. A direct Docker check failed before a reservation or Gemini request. The remaining allowance is 16,115 tokens for the interrupted baseline and 25,000 per variant. The harness requires the recorded checkpoint, matching sandbox image, a working sandbox probe and a successful baseline with eight reference results before allowing the variants. No one needs to run this optional experiment to open the recorded demo.

## A. Complete feature list

| # | Feature | Status |
|---|---|---|
| 1 | Native Windows startup (no WSL, no LangGraph, no meteorjson) | Verified |
| 2 | FastAPI health and Swagger | Verified |
| 3 | PDF upload and validation (type, size, page count) | Verified |
| 4 | Dataset upload and validation (CSV, JSON, NPY, NPZ; 4 MiB) | Verified (security tests) |
| 5 | Paper text extraction (PyMuPDF, per page) | Verified (incl. 15-page arXiv Adam PDF) |
| 6 | Equation extraction | **Verified** on synthetic and real LaTeX-typeset PDFs (offline); symbolic form only when subscripts survive |
| 7 | Algorithm and methodology identification | Offline: 3 algorithms, refuses variants; Gemini: historical |
| 8 | Scientific claim extraction with page and verbatim excerpt | Verified; ungrounded claims are dropped |
| 9 | Scientific claim graph | Verified (API and UI) |
| 10 | Missing-detail detection | Verified |
| 11 | Assumption registry | Verified |
| 12 | Uncertainty-driven experimentation (pre-registered sweeps) | Verified; syntax correction added |
| 13 | Autonomous code generation | Offline verified; Gemini historical |
| 14 | Independent test generation, frozen before code | Verified; pre-freeze dependency, syntax and API checks |
| 15 | Autonomous error diagnosis | Verified (unit, integration); Gemini historical |
| 16 | Autonomous debugging and repair | Verified offline (fault injection); Gemini historical |
| 17 | Scientific claim verification | Verified; second review for amended tests |
| 18 | Experimental result comparison (metric and protocol gated) | Verified |
| 19 | Code version history | Verified (UI diff) |
| 20 | SQLite persistence | Verified |
| 21 | Alembic migrations | Verified (upgrade, no drift, downgrade, re-upgrade) |
| 22 | Checkpoint recovery after a hard kill | Verified |
| 23 | Cancel and resume | Verified (API and browser) |
| 24 | SSE streaming and replay | Verified; no reconnect on screen switch |
| 25 | Token tracking | Verified (offline: 0); Gemini historical |
| 26 | Execution and repair budgets | Verified; UI exposes all four |
| 27 | Persistent response cache | Verified (cross-process) |
| 28 | HTML report | Verified |
| 29 | ZIP package | Verified (integrity and path safety) |
| 30 | ZIP download in the browser | Verified |

## B. Verified features

Everything marked "Verified" in A. The evidence is in F.

## C. Implemented but not verified live

- **Live Gemini generation.** Exercised again on 25 December under the budgeted plan; see the live-validation section at the top.
  - **Seen working live:** the pre-freeze dependency correction (focal loss) and the shape-first review routing (centered RMS).
  - **Not triggered live:** the second review, the API-keyword correction and the experiment-script syntax correction. No such defects occurred.
  - **Not yet live (offline and Docker replay only):** the per-test review trigger, the regression revert, the objective test-defect analysis with reviewer override, and the pre-execution experiment dependency check. These were verified on the historical failures with scripted model responses. Whether Gemini's amendments then succeed is measured only by Stage 3.
- **Stage 3 ablation.** The corrected baseline is awaiting recovery. No comparison is available.
- **Quota exhaustion handling (429).** Mocked tests only; no 429 has ever been observed live. In plan mode the first 429 stops the plan (no wait-and-resume).
- **Gemini request timeout (180 s).** Configured; never triggered live.

## D. Partially completed features

| Feature | What works | Gap |
|---|---|---|
| Autonomy on new papers | Live on 25 December: 4 of 5 reproductions completed (historically 3 of 22), including the held-out and the unseen variant paper. | One attempt each. With a contract, 2 of 2 C runs ended *partial* on their own defective tests; the causes are fixed offline, not yet confirmed live. |
| Experiments | Pre-registered sensitivity sweeps, multiple seeds, syntax correction. | Sensitivity studies on synthetic data only; no original training protocol is reproduced. |
| Benchmark | Hard benchmark validated (textbook 4/8) and run live on 2 tasks. | All of A, B and C scored 16/16: still no separation for this model. Ablation pending. |
| Equation SymPy forms on real PDFs | Real-PDF equations are matched and shown verbatim. | When the PDF flattens sub/superscripts (`mt−1`), no symbolic form is derived (deliberately: it would be wrong). OCR is not implemented. |
| Full-paper reproduction | Correctly refused: every report says "component-level". | Not a goal of this system. |

## E. Remaining bugs and known weaknesses

| Priority | Issue | Impact | Resolution |
|---|---|---|---|
| P2 | The regression guard only catches a formula change that breaks a test which **passed** before. If no passing test covers the changed equation, a test-tuned formula change can survive until review. If a passing test was itself wrong and a correct repair breaks it, the correct repair is reverted; the persistent failure then goes to review. | A wrong formula is still possible when test coverage is thin; it is never reported *supported* without a passing independent test. | Stage 3 measures how often this happens live. Mutation testing already flags weak suites. |
| P2 | The objective test-defect analysis covers two defect kinds: implementation-independent assertions and broadcast-only shape mismatches. Other invalid expectations, such as a wrong closed-form value computed *from* the implementation's output or a too-tight tolerance, still go to the LLM reviewer. | Those cases still depend on reviewer judgement (Stage 2: SRH's second assertion is too tight, 0.70719 vs 0.70711 at `rtol=1e-4`). | Deliberately conservative: anything uncertain is not excused. |
| P2 | A broadcast-shape amendment assumes the claim is about values. If a paper fixed a reduced output shape, the amended test would need an explicit shape assertion; the amendment evidence asks for one. | Small; depends on the amending model. | Recorded in each amendment's justification. |
| P2 | The four new safeguards are verified offline and in a Docker replay with scripted model responses, not yet in a live Gemini run. | Their live benefit (fewer wasted tokens, fewer *partial* runs) is an estimate. | Stage 3 (prepared, needs approval). |
| P2 | Real-PDF claims are matched by the scripted provider's fixed sentence patterns; 2 of 6 Adam claims exist only in the synthetic summary. | Offline runs on real papers cover fewer claims (correctly). | Use Gemini for real papers. |
| P3 | The lazy 3D example bundle is about 620 kB (Vite warning). | Only loaded for illustrative examples. | Optional code splitting. |
| P3 | The sandbox image tag `latest` is mutable. | Reproducibility depends on rebuilding the same image. | Pin by digest in reports. |
| P3 | Windows PowerShell resolves `localhost` to IPv6 first; Uvicorn binds IPv4. | Browsers are unaffected (verified); scripts must use `127.0.0.1:8000`. | Documented; launcher fixed. |

**Fixed after Stage 2** (regression tests from the real failures; see "Offline scientific reliability fixes"):
- **P1** the review trigger required the exact same failing set (`run-6b931472cf80`): now per test;
- **P1** a formula-tuning repair with an unchanged interface (`run-6b931472cf80`): now reverted when it breaks a passing independent test;
- **P2** an LLM reviewer confirmed a shape-defective test (`run-b470e726baf9`): objective evidence now routes it to amendment and overrides a "valid" review;
- **P2** a torch experiment script (`run-e884f8439f55`): now checked and corrected once before execution, and the repair prompt lists the sandbox libraries.

**Fixed in the final reliability phase** (each with regression tests):
- offline equation matcher could not read LaTeX-typeset PDFs;
- experiment scripts with syntax errors were dropped;
- no second review of an amended test that still failed;
- test API misuse was only found after a sandbox run;
- shape-mismatch test bugs triggered code repairs;
- `RunView` remounted on every screen switch;
- the scripted provider grounded textbook Adam on a variant paper;
- the root launcher's readiness check never succeeded;
- `fix_experiment.md` had a corrupted line;
- the Gemini chain runner continued after a refusal or harness error;
- plan mode now stops on the first 429 instead of waiting and resuming.

## F. Actual test results (all with real Docker)

**Re-run after the offline scientific reliability fixes:**

| Suite | Result | Evidence |
|---|---|---|
| Backend: unit, integration, security, Docker isolation (`Verify-ReproForge.cmd`) | **337 collected, 337 passed, 0 failed, 0 errors, 0 skipped** (unit 176, integration 84, security 77) | `windows-native/verification/reports/20261226-012521/` |
| Live HTTP and Docker checks (`live_checks.py`) | **9/9 passed**; the offline Adam, focal-loss and attention runs are all supported, as before; 0 containers and 0 volumes left | `windows-native/verification/live-checks-20261226-013515.json` |
| Hard benchmark validation (Docker, no model) | **4/4 tasks valid**: faithful 8/8, textbook 4/8, unchanged | `benchmarks/hard/validate.py` |
| Frontend unit tests (`npm test`) | **23 passed, 0 failed** (frontend code unchanged) | |
| Evidence database | not modified: last write at the end of Stage 2 (00:23:14, same second as the last ledger entry), WAL empty; this phase opened it read-only only. SHA-256 prefix now `52AD9DE055F9CEFE` (post-Stage-2 baseline) | `gemini-evidence/storage/reproforge.db` |

**New regression tests (26):** `tests/integration/test_scientific_reliability.py` (25, including 2 replays of the historical runs in the Docker sandbox) and `test_gemini_budget.py` (+1, the Stage 3 plan). Browser e2e suites were not re-run: no frontend code or API shape changed. Records gained only additive fields: `passed_tests` and `test_versions` on test runs, `reverted` on repairs, `objective_override` on reviews, and a new `test_audit` kind.

**Earlier in the final reliability phase:**

| Suite | Result | Evidence |
|---|---|---|
| Backend (`Verify-ReproForge.cmd`) | 311 collected, 311 passed, 0 skipped | `windows-native/verification/reports/20261225-233810/` |
| Live HTTP and Docker checks (`live_checks.py`) | **9/9 passed**, 0 containers and 0 volumes left | `windows-native/verification/live-checks-20261225-234524.json` |
| Alembic migrations (disposable database) | passed: no schema drift, downgrade, re-upgrade | `scripts/verify_migrations.py` |
| Frontend unit tests (`npm test`) | **23 passed, 0 failed** | |
| TypeScript and production build | passed (chunk-size warning only) | `npm run build` |
| Browser journey (Edge, real backend, real Docker) | **18/18 steps passed**, 0 console errors | `frontend/e2e/journey.mjs` |
| All 18 saved genuine Gemini runs, all 4 screens, in the browser | **18/18 rendered without errors**, at most 2 evidence fetches each | `frontend/e2e/saved-runs.mjs` |
| Hard benchmark validation (Docker, no model) | **4/4 tasks valid**: faithful 8/8, textbook 4/8, all traps fail, deterministic | `benchmarks/hard/validate.py` |
| Real arXiv Adam paper, end to end over HTTP | completed: 5 equations, 4 claims supported, 14 tests passed, 1 skipped | §D, item 1 |
| One-click launcher | `--check` exit 0; full start exit 0 in 28 s, health OK, UI HTTP 200 | `Start-ReproForge.cmd` |
| Gemini harness refusal (network blocked as a safety belt) | 4/4 cases refused with exit 5 before any request; no ledger created | §N |
| Clean install on a fresh copy | passed earlier on 25 December; dependencies unchanged since | §M |

**Skipped tests:** none. The one skipped test that existed earlier now runs on Windows through a directory junction.

**Regression tests added in this phase (51):**

| File | Tests | Covers |
|---|---|---|
| `test_math_normalization.py` | 16 | real arXiv strings, structural patterns, verbatim grounding |
| `test_experiment_syntax_fix.py` | 4 | experiment-script correction |
| `test_second_review.py` | 5 | second review and shape routing |
| `test_sandbox_env.py` | +4 | API keywords, shape diagnosis, signatures checked inside the image |
| `test_test_syntax_fix.py` | +1 | API-keyword pre-freeze correction |
| `test_hard_benchmark.py` | 14 | task structure, PDFs, hidden-material isolation, offline refusal |
| `test_gemini_budget.py` | 7 | plan enforcement |

The browser journey gained the screen-switch step. It was proven to fail on the old code (5 reconnections) and to pass on the fix.

## G. Genuine Gemini evidence (historical, 24 December)

Model `models/gemini-3.5-flash-lite`, free tier, no billing change, no 429 observed. There were 32 × `503 UNAVAILABLE` and one connection reset, all handled by bounded retries.

| Paper | Best run | Outcome |
|---|---|---|
| Adam | `run-29f0bff1789e` completed | 5/5 tests, 3/3 claims supported, 2 experiments, mutation 75%, 17,059 tokens |
| Scaled dot-product attention | `run-40c69acf85bd` completed | 6/6 tests, 3/3 supported, mutation 58%, 9,612 tokens |
| Focal loss | `run-79127e5944fe` completed | 5/5 tests, 3/3 supported, mutation 92%, 14,223 tokens |
| LayerNorm (held out) | `run-7590fcd36eec` partial | 6/7 passed; 2 claims supported, 1 inconclusive (defective rewritten test: the case the second review now addresses) |

All 22 runs: 3 completed, 17 partial, 2 failed (both on provider 503 errors). 13 of the 18 incomplete runs failed on defects in Gemini-written tests or harness. Today's changes target the remaining recurring defect types:
- invalid API keywords: runs `3f258310102f`, `79127e5944fe`;
- shape-mismatch test bugs: `9adc44658473`, `594a42e04827`;
- a defective amended test: `7590fcd36eec`;
- unparseable experiment scripts: `9ee046fba0c7`.

Re-scoring stored runs under current rules (read-only copy; the original database hash was verified unchanged) changes 14 claims in 8 runs, every one of them to *inconclusive*.

## H. Token consumption

| Scope | Tokens |
|---|---|
| Historical Gemini workflow runs (22, 24 December) | 223,357 (123,782 prompt + 99,575 output) over 120 attempts |
| Historical probes and A/B baselines | 15,735 |
| **Historical total** | **239,092** |
| **25 December, plan stage 1** | **52,481** (24,234 prompt + 28,247 output), 23 attempts, 0 failed |
| **25 December, plan stage 2** | **36,633** (21,460 prompt + 15,173 output), 16 attempts, 0 failed |
| **25 December total** | **89,114** of the 300,000 aggregate cap; caps reserved for these 9 steps were 221,000 |
| **All-time total** | **328,206** |

## I. Benchmark results

- **Historical benchmark (genuine Gemini):** A 24/24 (6,234 tokens), B 24/24 (5,919 tokens), C 24/24 (41,020 tokens). There was no correctness advantage for C on textbook components.
- **Hard benchmark (genuine Gemini, 2 tasks):** A 16/16 (3,266 tokens), B 16/16 (3,229 tokens), C 16/16 (30,138 tokens). There was no separation even on variant tasks, because the model read the variants correctly from a single prompt. Details are in [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md).
- **Measures:** reference pass rate, trap-test pass rate, claim coverage, assumption handling, repairs, tokens and time.
- **Ablations:** C without repair, and C without experiments. Removing independent verification is condition B.

## J. Security verification

All controls verified with real Docker (77 security tests and live checks):
- Generated code runs only in Docker: non-root (uid 10001), network disabled, read-only root, all capabilities dropped, `no-new-privileges`.
- CPU, memory, process, time and output limits apply.
- Containers and volumes are cleaned up, including after a hard kill.
- Dataset validation and path-traversal blocking (including junction escapes) hold.
- PDF prompt-injection attempts are recorded and treated as data.
- No API key appears in any repository file.
- CORS allows only `http://localhost:5173`.

This phase added no host execution:
- **API-signature probe:** my own fixed inspection script, run inside the sandbox image with no network, read-only and as uid 10001.
- **Experiment-script corrections:** pass the same static policy scan, which a test proves by rejecting a correction that imports `subprocess`.

## K. Frontend integration status

The frontend talks only to FastAPI. The 18-step browser journey covers every screen and control:
- upload, objective and budget; the live run and activity stream;
- extraction, claims, code and diff, the claim graph, tests, experiments and assumptions;
- the report, HTML report and ZIP check;
- refresh, reopen, cancel and resume, and **screen switching during a run without remount**;
- the illustrative examples, phone and tablet layouts, long file names, and network loss with recovery.

All 18 saved genuine Gemini runs render on every screen.

## L. PS15 requirement compliance

The official PS15 statement and judging weights are not in the project files; criteria come from the repository's earlier review and your brief.

| Requirement | Evidence | Remaining gap | Status |
|---|---|---|---|
| Algorithmic correctness | Frozen independent tests; reference tests; 3 completed genuine Gemini runs; hard benchmark validated | Hard benchmark not yet run live | **Met, limited scope** |
| Unit test pass rate | 337/337 backend, 23/23 frontend, executed assertions only | Live generated-test pass rates vary | **Met** |
| Fidelity to methodology | Page-grounded claims; real LaTeX PDFs now yield their equations verbatim; variant papers refused offline | No OCR; flattened subscripts give no symbolic form | **Met** |
| Reproducibility | Seeds, frozen-test hashes, versions, environment manifest, ZIP | Mutable image tag | **Met, minor gap** |
| Code and documentation quality | Typed frontend, separated agents, browser tests, this report | Some untyped API responses | **Met** |
| Autonomous implementation | Dynamic routing: repair, review, second review, amendment, experiment correction, budgets | 3/22 live completions historically | **Partial** |
| Experimental result comparison | Pre-registered sweeps; metric and protocol gating; NaN and inf unusable | Sensitivity studies only | **Met, limited scope** |
| Missing-detail handling | Assumption registry; benchmark tasks each contain one unspecified detail | Live measurement pending | **Met** |
| Innovation and agentic AI | Tests frozen before code, test-tuning guard, second review, evidence graph | Ablation pending | **Met** |
| Technical feasibility | Clean install, one-click launcher, free tier only | Docker Desktop required | **Met** |
| Real-world impact and scalability | Honest component-level reproduction; one active run per project | Single machine | **Partial** |

## M. Installation instructions

**Original PC:** `.\Start-ReproForge.cmd` from the project root.

**Another Windows PC** (Python 3.13 x64, Node.js 24, Docker Desktop running):

```powershell
cd windows-native
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --no-deps -r backend\requirements.windows.lock.txt
.\.venv\Scripts\python.exe -m pip check
cd ..
docker build -t reproforge-sandbox:latest windows-native\backend\sandbox     # the launcher also offers this
.\Start-ReproForge.cmd                                                       # runs npm ci on first start
```

## N. Staged Gemini validation plan (stages 1 and 2 ran on 25 December; stage 3 interrupted)

**How the budget is enforced in code** (`windows-native/verification/gemini_budget.py`, enforced by `gemini_live.py`):

1. **No plan, no call.** Without `RF_GEMINI_PLAN=gemini-validation-2026-12`, `RF_GEMINI_PLAN_APPROVED=1` and the approved stages in `RF_GEMINI_STAGES`, every command that could call Gemini exits with code 5 before a client exists. This was verified with the network blocked.
2. **Fixed steps.** Each step listed below runs at most once and only in an approved stage.
3. **Per-step cap.** Every Gemini client created during a step gets `token_budget ≤` the step's remaining cap, and every workflow run gets `max_tokens ≤` it. The client refuses any request whose reserved size exceeds its budget.
4. **Aggregate cap of 300,000 tokens.** Before a step starts, its whole cap is reserved. The step is refused unless `measured tokens of finished steps + caps of unfinished steps + this cap ≤ 300,000`, so worst-case spend can never exceed the aggregate.
5. **Stop rules.** The first 429 stops the plan, with no wait-and-resume. The chain runner stops at any non-zero exit.
6. **Free tier only.** No billing setting is read or changed.

| Stage | Steps | Hard caps | Expected (from 24 Dec actuals) |
|---|---|---|---|
| **1 · validation** | model check (1,000); invalid-test review probe (15,000); reproductions of Adam, LayerNorm (held out), focal loss and attention, plus unseen `hard_distance_attention` (25,000 each) | 141,000 | about 70,000 |
| **2 · hard benchmark** | A, B and C on `hard_srh_adam` and `hard_centered_rms_norm` (40,000 each) | 80,000 | about 45,000 |
| **3 · ablation** (optional) | full C on the corrected code (`benchc`, 25,000), then C without repair and C without experiments (50,000), all on `hard_srh_adam` | 75,000 | about 45,000 (Stage-2 C used 14,525) |
| **Total** | 11 steps | **296,000 ≤ 300,000 aggregate** | **about 135,000** (97,999 already used) |

For every run the harness records the model, run id, paper, generated files, tests passed, failed and skipped, claims by verdict, repairs, experiments, prompt, output and total tokens, cache hits, time, final status and the exact failure reason.

**Current ledger.** Stages 1 and 2 used 89,114 tokens. Stage 3 used 8,885 of 75,000, leaving 66,115. The plan total is 97,999 of 300,000. After a successful recovery and both variants the planned maximum is 164,114. Stage 3 reserves a conservative UTF-8 input estimate including the response schema and the full output allowance before each generation attempt. This may stop a run early. See the recovery status above.

## O. Estimated completion time

| Item | Estimate |
|---|---|
| Stage 1 | 1 to 1.5 hours (mostly model latency and 503 retries) |
| Stage 2 | about 1 hour |
| Stage 3 (3 C runs) | about 1 hour |
| Writing up live results | 1 hour |

## P. Evidence-based completion percentage

Same 25-item engineering rubric as before (1 = verified, 0.5 = partial):
- **Verified (22):** the previous 21, plus equation extraction, now verified on real PDFs.
- **Partial (3 × 0.5):** autonomy on new papers (4/5 live completions today, but both contract runs of C ended partial on their own defective tests), experiments (sensitivity only), benchmark (hard benchmark run live but still at the ceiling; ablation pending).

**(22 + 3 × 0.5) / 25 = 94%**, unchanged by the live run. The live evidence improved autonomy (4/5 completions) but exposed two P1 gaps in the review and test-tuning safeguards. Both are now fixed offline (§E). The autonomy item stays partial until a live run confirms the fixes, so the score is still **94%**. This is engineering readiness, not a live success rate.

## Q. Hackathon submission readiness

The recorded walkthrough is available in [DEMO_EVIDENCE.html](DEMO_EVIDENCE.html). Follow the [two-minute script](DEMO_SCRIPT.md). A live run requires a working Docker engine and sandbox image. This session could not verify that route.

Four of five Gemini component reproductions completed. All three approaches tied on the two-task benchmark. The later safeguards have offline evidence only. No ablation result or token savings from those changes can be claimed.

The project remains local. Nothing was committed, pushed or submitted.
