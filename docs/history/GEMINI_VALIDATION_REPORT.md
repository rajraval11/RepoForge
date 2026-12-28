# Genuine Gemini validation · 24 December 2026

> **Historical genuine results (24 December 2026).** These live Gemini results remain valid evidence. No Gemini request was made during the 25 December audit. See [FINAL_VERIFICATION_REPORT.md](../FINAL_VERIFICATION_REPORT.md).

> Historical report. Paths refer to the original testing layout. The [Windows guide](../../windows-native/README.md) lists the current locations for saved runs and verification evidence.

All results here come from **real Gemini generations** (`models/gemini-3.5-flash-lite`). The generated code and tests were executed in the Docker sandbox, and every number below was read from persisted telemetry and execution records. Scripted offline results are reported separately in [OFFLINE_VERIFICATION_REPORT.md](OFFLINE_VERIFICATION_REPORT.md) and [BENCHMARK_RESULTS.md](../BENCHMARK_RESULTS.md).

Raw evidence:
- `windows-native/verification/gemini-evidence/live.jsonl`: one append-only record per step.
- `windows-native/verification/gemini-evidence/storage/`: SQLite database, run logs, versioned files and ZIPs.
- `verification/benchmark-results/gemini-live-20261224.json` in private storage: machine-readable copy.
- `windows-native/verification/gemini-reevaluation.json`: earlier runs re-scored under the final rules.

## 1. Model, quota and cost

| Item | Measured |
|---|---|
| Model | `models/gemini-3.5-flash-lite` supports `generateContent` and `countTokens` |
| Billing | No billing setting was read or changed. Free-tier status cannot be read through the API. Requests were designed to stop at the first 429. |
| Quota signals | **None.** No 429 or `RESOURCE_EXHAUSTED` was ever received. |
| Failed attempts | 33: 32 × `503 UNAVAILABLE` (provider "high demand") and 1 connection reset. Most were retried within the bounded retries. Two runs ended `failed` after three consecutive 503s. |
| Workflow runs | 22 (18 harness, 4 over real HTTP via the launcher's `--gemini` mode), including the 2 verification attempts of the final reliability pass (§8) |
| Tokens, workflow runs | 223,357 (123,782 prompt + 99,575 output) over 120 real API attempts (193,004 before §8) |
| Tokens, probes and A/B baselines | 15,735 |
| **Total Gemini tokens** | **239,092** (208,739 before §8) |
| Cache | 23 hits saved 53,494 previously recorded tokens. A separate process got a cache hit with a token budget of 0, so no new request was possible. |

## 2. Phase 1 · Reproductions (no interface given; Gemini read the paper)

| Paper | Best run under the final code | Outcome |
|---|---|---|
| Adam | `run-29f0bff1789e` **completed** | 3 claims, 5 equations, 2 missing details extracted. 5/5 frozen independent tests passed. 3/3 claims **supported**. 2 controlled experiments (alpha sensitivity **material**, epsilon negligible); both assumptions investigated. Mutation score 75%. A rescaling-invariance test was amended after independent review, because ε makes the invariance approximate. Two experiment scripts were repaired from their stack traces. 17,059 tokens, 71 s. |
| Scaled dot-product attention | `run-40c69acf85bd` **completed** | 6/6 tests passed, 3/3 claims **supported**, 1 experiment (dropout: negligible), mutation score 58%, 1 autonomous repair (input validation). 9,612 tokens. |
| LayerNorm (**held out**: no reference implementation, no scripted knowledge) | `run-9adc44658473` partial | 5 passed, 1 failed, 1 errored. `claim_rescaling_invariance` **supported**. `claim_batch_independence` **contradicted under tested conditions**: the generated code returns different shapes for 1-D and batched input after two repairs. `claim_zero_mean_unit_var` **inconclusive** because one test was a Hypothesis defect. |
| Focal loss | `run-1e0a5a17e6a2` partial | Gemini's suite gated every test on PyTorch, which is not in the sandbox. One test defect was amended, then all 5 tests skipped, so all 3 claims are **not_tested**. No false contradiction. |

All 20 runs: Adam 4 (2 harness, 1 HTTP, 1 benchmark C), LayerNorm 4, focal loss 7 (including 2 benchmark C), attention 5 (including 3 HTTP and 1 benchmark C). Every run's stored verdicts equal a recomputation from its stored evidence (0 invariant violations). In every run, tests were frozen before any source existed and were written only by the verification agent.

**Reference tests vs Phase 1 code.** The Phase 1 runs scored 0–2/8 on the reference tests, because the generated interfaces differ from the reference names, not because of numerical errors. Adam used `adam_update`; the reference expects `adam_step`. LayerNorm's `layer_norm(x, gamma, beta, epsilon)` cannot be called as `layer_norm(x)`. Attention returns only the output, not `(output, weights)`. The benchmark (§4) gives every condition the same interface contract so that the scores are comparable.

## 3. Phase 2 · Autonomous agent probes (live Gemini, executed in Docker)

| Probe | Result |
|---|---|
| **Invalid scientific test** (`assert square(3) == 6` against a correct `square`) | The reviewer, without seeing the implementation, judged it invalid ("wrong hand-derived expected value") and amended it. In Docker, the amended test **passed on `x*x` and failed on `x+x`**. 685 tokens. |
| **Diagnosis and repair from evidence** | A mutant the frozen tests detect (`beta1 * m` → `beta1 / m`) was injected into Gemini's own passing Adam code. 6 test failures; diagnosis `numerical_instability`. Gemini, **never shown the tests**, found the root cause, and the code then **passed 7/7**. 2,897 tokens. |
| **End-to-end recovery over HTTP** (`run-03b4219e514d`) | One run, starting from a flawed cached suite: torch-gated suite diagnosed as a test defect and amended (v2), numerical instability diagnosed and repaired, a Hypothesis strategy defect reviewed and amended (v3). Final result: 5 passed and 1 errored; 2 claims supported and 1 inconclusive. |
| **Persistent cache** | Hit in a new process with budget 0; 0 new tokens; 1,956 tokens saved |
| **Untested / inconclusive handling** | Skipped suites gave `not_tested`. Collection errors, import failures, Hypothesis setup defects and tests the reviewer rejected all gave `inconclusive`. Unsupported reported results (MNIST, COCO) were recorded as "not compared". |

## 4. Phase 3 · Benchmark (same model, same paper, same interface contract, cache off)

All three conditions received identical PDFs and identical interface-contract text; C received it as the run objective. Scoring uses the independent reference tests (8 per paper) executed in Docker. One attempt per condition.

| Paper | A · single prompt | B · self-tests + debug | C · full ReproForge |
|---|---|---|---|
| Adam | **8/8** · 2,300 tok · 4 s | **8/8** · 2,075 tok · 5 s | **8/8** · 16,785 tok · 58 s · 3 claims: 2 supported, 1 partially supported |
| Attention | **8/8** · 1,860 tok · 4 s | **8/8** · 1,838 tok · 5 s | **8/8** · 11,909 tok · 24 s · 3 claims inconclusive (own tests failed to collect) |
| Focal loss | **8/8** · 2,074 tok · 10 s | **8/8** · 2,006 tok · 9 s | **8/8** · 12,326 tok · 45 s · 2/2 claims supported (first attempt failed on a 503) |
| **Total** | **24/24 · 6,234 tok** | **24/24 · 5,919 tok** | **24/24 · 41,020 tok** |

**Interpretation.**
- With the interface supplied, this model implements these three well-known components correctly in a single prompt, so **C shows no reference-score advantage, at about 6.6× the tokens and 6–10× the time.**
- C's added value here is the evidence: claims tied to page excerpts, verdicts from executed tests, experiments and a reproducible package. That evidence is only as good as its generated tests. In Adam C, one generated test failed reference-correct code. In attention C, the generated tests did not collect.
- The earlier scripted benchmark showed C detecting seeded bugs that A and B missed. That result is from developer-written fixtures and is not replicated here.
- **Ablation was not run.** Every condition already scores 8/8, so removing repair or experiments cannot show a difference in reference score, and spending quota on it would not be informative.

## 5. Bugs found by live testing and fixed (all with regression tests)

| Live observation | Fix |
|---|---|
| `run-3a2b7595fd86`: a repair changed Adam's default `epsilon` from 1e-8 to 0.0 "for bound compatibility" to satisfy a **scientifically wrong** test | **Test-tuning guard.** A repair that changes a public default, parameter list or function name is rejected and the test is sent to independent review |
| `run-60e9198a4bb9`: a test the reviewer had judged invalid was still counted, giving `partially_supported` | Reviewer-rejected, unamended tests are excluded from verdicts |
| `run-68f0d0c717cb` and `run-375524ab8304` (and historical `run-a529d28a6bbe`): one syntax slip in the generated tests ended the run with nothing tested | One bounded syntax correction before freezing |
| `run-58bee5802533`: `hypothesis.errors.InvalidArgument` from the test's own strategy was scored as a scientific failure | Hypothesis setup defects become `error`, and the tests are sent for review |
| `run-526e52919cbc`: **all 3 focal-loss claims contradicted** while every test failed on `No module named 'torch'` | Import failures inside tests become `error`, never a contradiction |
| Adam benchmark C: a repair left the code unchanged and the run ended without review | An unchanged repair triggers independent review of the failing test |
| `run-1e0a5a17e6a2`, `run-15b45e5f2772`, `run-1a272ac21a1f`: whole suites skipped on PyTorch | A suite gated on a missing library is treated as a test defect, with one recorded amendment. This worked live in `run-03b4219e514d`. |

**Re-scoring earlier runs** (read-only copy; original database hash unchanged): 5 claims in 3 runs change, and none of them upward. The 3 false contradictions in `run-526e52919cbc` become `inconclusive`. Two `partially_supported` claims that rested on reviewer-rejected tests become `inconclusive`.

## 6. Phase 4 · Reliability changes

| Area | Change | Verification |
|---|---|---|
| Output collection | `/work/out` is streamed under hard caps: 16 MiB aggregate, 5 MiB per file, 256 files. Container logs are capped at 64 KiB. Overflow is recorded as `resource_limitation`, not as a code bug. | Real Docker: 60 MiB written by untrusted code was rejected, with host memory peaking below 40 MiB; 400 files rejected; an oversized single file dropped while the others were kept |
| Token budget | A call is sent only if prompt estimate + the task's output cap fits the remaining budget | Unit tests: an over-budget call is never sent; an in-budget call is accounted |
| Request time | 180 s per Gemini HTTP request | Configured; not triggered live |
| Quota | First 429 raises `QuotaExhausted`: the run fails safely with `LLM_QUOTA_EXHAUSTED`, can be resumed, and is never switched to another provider | Mocked-client test; not observed live because no 429 occurred |
| Sandbox security | Unchanged: no network, non-root, read-only root, all capabilities dropped, cgroup limits | 20 isolation tests on real Docker |

Suite through `Verify-ReproForge.cmd` at the end of Phase 4: 248 collected · 247 passed · 0 failed · 0 errors · 1 skipped (symlink permission on Windows). Offline live HTTP checks: 9/9. The final counts after §8 are **259 collected · 258 passed · 0 failed · 0 errors · 1 skipped**.

## 7. Limitations

- **Model reliability varies a lot from run to run.** Of the first 20 workflow runs, 2 ended `completed`, 16 `partial` and 2 `failed` (both on 503 overloads); §8 categorizes all 18 and records 2 further attempts after the fixes. Most partial runs were caused by defects in **Gemini-generated tests**: wrong conditional bounds, ragged Hypothesis inputs, PyTorch dependencies, invalid strategy arguments, syntax errors. The system now classifies these as non-evidence, but it cannot turn a bad test suite into evidence.
- The independent reviewer can be wrong. It once judged torch-dependent tests valid, and once amended a wrong bound only by loosening the tolerance. Amendments are flagged for human review in every report.
- Each condition and paper was run once. No confidence intervals.
- The short PDFs are synthetic summaries of well-known methods. A model may know these algorithms from training data, which favors the single-prompt baseline. Only one paper is held out.
- Experiments are sensitivity studies on synthetic data. No original training protocol was reproduced.
- The real 15-page arXiv paper was not re-run in this phase.
- Browser integration with the actual frontend remains unverified.

## 8. Final reliability pass (backend frozen after this)

### 8.1 Root causes of the 18 incomplete runs

Each run was classified from its stored diagnoses, test records, execution log and file versions (read-only scripts `verification/categorize_runs.py`, `run_detail.py`, `show_conftests.py`, `show_file.py`).

| Root cause | Runs | Count | Status |
|---|---|---|---|
| Generated tests depend on PyTorch, which the image does not contain | `526e52919cbc`, `1e0a5a17e6a2`, `15b45e5f2772`, `1a272ac21a1f` | 4 | **Fixed in this pass** (8.2 a, b, d) |
| Invalid test inputs or test assertions: ragged nested lists, float32 strategy bounds, `assert_allclose` on `(1, 4)` vs `(4,)` with equal values, Hypothesis `ExceptionGroup` | `60e9198a4bb9`, `58bee5802533`, `594a42e04827`, `9adc44658473`, `03b4219e514d` | 5 | Partly fixed: setup defects earlier; ragged inputs and unconfirmed amended tests in this pass (8.2 e, f); prompt hints added |
| Model-written `tests/conftest.py` used a non-existent Hypothesis keyword (`derender=True`, `derand=True`), so no test ran; diagnosed as an implementation bug and "repaired" in the code | `aeb167f79d92`, `be5b978478a1` | 2 | **Fixed in this pass** (8.2 c) |
| Unparseable generated tests and no correction | `68f0d0c717cb`, `375524ab8304` | 2 | Fixed earlier (one bounded correction) |
| Repair loop ended on a disputed assertion (test tuning of Adam's ε; unchanged repair) | `3a2b7595fd86`, `3f258310102f` | 2 | Fixed earlier (tuning guard; unchanged repair → review) |
| Gemini `503 UNAVAILABLE` three times in a row | `185d20da57c3`, `7a8d67376c9b` | 2 | Not a backend defect: bounded retries, failed safely |
| Both experiment scripts unparseable, so no experiment ran (all tests passed) | `9ee046fba0c7` | 1 | **Not fixed** (single occurrence, experiments are outside this pass) |

In 13 of the 18 runs the root cause was a defect in a Gemini-written test or test harness, not in the generated implementation.

### 8.2 Fixes (generic; no paper-specific logic)

a. **Exact sandbox libraries.** `app/services/sandbox_env.py` reads the installed packages from the image (`runner.py manifest`), falling back to the pinned `sandbox/requirements.txt` list when the probe is unavailable. The verification agent receives this list verbatim (installed versions plus "NOT installed: torch, tensorflow, jax, pandas, numba, cupy") in every test-generation, test-fix and test-review request. The hard-coded "PyTorch is NOT installed" lines were removed from those prompts, so a torch-enabled image is described correctly. A unit test keeps the fallback list equal to `requirements.txt`.

b. **Pre-freeze dependency check.** Before tests are frozen, every generated test file is parsed. Imports, from-imports and `pytest.importorskip` of modules outside the installed set (plus the standard library and `reproduction`) are flagged. Syntax errors and unavailable imports share the single bounded correction that existed for syntax errors. The original file's SHA-256 and the errors are recorded in `test_generation_fix`. If the correction fails, the file is still frozen and the residual imports are recorded.

c. **Framework-owned `tests/conftest.py`.** Any model-supplied conftest is discarded and the deterministic profile (`derandomize=True`, `deadline=None`) is written by `system`. None of the 18 model conftests defined fixtures, so nothing was lost. If a conftest ever fails to load, the diagnosis is `test_defect` and the profile is restored deterministically, as a recorded amendment, without an LLM call.

d. **Missing library at run time.** Failures that only show `No module named '<library>'` inside tests are routed to a recorded test amendment that removes the dependency. They no longer go to independent review.

e. **Ragged test inputs.** `ValueError: setting an array element with a sequence` becomes a test-setup defect (no assertion executed) and goes to review, not to code repair.

f. **Invalid tests are explicitly inconclusive.**
   - A test skipped because a library is missing now counts as an invalid test, so its claim is `inconclusive`. It was `not_tested` before.
   - A test that the reviewer already found defective and rewrote, that still fails, and whose rewrite no later review confirmed, can no longer contradict a claim. Its passes still count.
   - Reviewer-rejected tests and setup defects were already treated this way.

Unchanged: tests are still frozen before any implementation exists; amendments still require recorded justifications; verdicts remain a deterministic function of executed evidence; the sandbox policy (no network, non-root, read-only root, capabilities dropped, cgroup limits, output caps) was not touched.

### 8.3 Two live verification attempts (cache off, Phase 1 conditions: no interface given)

| Paper | Run | Result |
|---|---|---|
| Focal loss | `run-79127e5944fe` **completed** | Gemini again wrote `import torch`. The pre-freeze check caught it, and the single correction ported the checks to NumPy before freezing. A Hypothesis keyword typo (`element_st=`) was then diagnosed as a test defect and amended once. Result: 5/5 tests passed, 3/3 claims **supported**, 1 experiment (γ sensitivity material, no reported value to compare), mutation score 92%. 14,223 tokens, 76 s. It is the first completed focal-loss run on Gemini (0 of 7 before). Reference tests 1/8, because of the interface mismatch described in §2. |
| LayerNorm (held out) | `run-7590fcd36eec` partial | 6 passed, 1 failed. Two claims **supported**. The reviewer correctly amended two tests for zero-variance rows. However, `test_batch_independence` compares `layer_norm(x_batch)[0]` with `layer_norm(x_single)` for independently generated arrays (falsifying example: `x_single=[[1,0,0,0,0,0]]`, `x_batch[0]=zeros`), and the amendment kept that defect. The implementation is a correct per-row LayerNorm. The run stored `contradicted_under_tested_conditions`, which led to fix 8.2 f; under the final rules the claim is **inconclusive**. 16,130 tokens, 114 s. |

Both attempts used the detected library list (`hypothesis 6.115.0, numpy 1.26.4, pytest 8.3.3, scikit-learn 1.5.2, scipy 1.13.1, sympy 1.13.3`; torch absent). No 429 was received; one 503 per run was retried.

**Re-scoring all stored Gemini runs under the final rules** (`verification/gemini-reevaluation.json`, read-only copy; original database hash verified unchanged): 14 claims in 8 runs change. Every change is to `inconclusive`, from `contradicted_under_tested_conditions` (6), `partially_supported` (5) or `not_tested` (3). None moves toward support. Two older batch-independence "contradictions" (`9adc44658473`, `594a42e04827`) were checked by hand. Their implementations were correct, and the tests failed only on a `(1, 4)` vs `(4,)` shape mismatch with identical values.

### 8.4 Regression tests

`Verify-ReproForge.cmd` (report `windows-native/verification/reports/20261224-180603/`): **259 collected · 258 passed · 0 failed · 0 errors · 1 skipped** (`test_safe_join_blocks_symlink_escape`, symlinks not permitted on this Windows account). There are 11 new tests: `tests/unit/test_sandbox_env.py` (6), 4 in `tests/integration/test_test_syntax_fix.py`, and 1 in `test_verdict_evidence.py`. Two existing assertions were intentionally updated: torch import failures now route to `amend_tests`, and all-skipped-on-torch claims are now `inconclusive`. The ad-hoc helper `verification/pytest_subset.py` uses a newer user-site pytest; with it, two parametrized dataset tests error on Windows' 32,767-character environment-variable limit (`PYTEST_CURRENT_TEST`). The official launcher run is unaffected.

### 8.5 Remaining limitations after the freeze

- The reviewer can still miss a defect in its own rewrite (run `7590fcd36eec`). This now yields `inconclusive` instead of a false contradiction, but the claim is not evaluated; a second review of amended tests is not implemented.
- An `assert_allclose` shape mismatch with equal values is still scored as an assertion failure, because it can also be a genuine interface bug.
- `ValueError: setting an array element with a sequence` is always treated as a test defect, even if the implementation itself builds the ragged array. That direction is conservative (`inconclusive`).
- Experiment scripts with syntax errors get no correction.
- The implementation and experiment prompts still describe the default image (no torch) statically. Only the verification agent receives the detected list.
- The library probe starts one extra sandbox container per run (about 1–3 s).
- Overall: 3 of 22 Gemini workflow runs completed. Single attempts, synthetic papers, unverified browser integration and clean install, as listed in §7.
