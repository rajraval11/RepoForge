# Benchmarks and scientific evidence

## Stage 3 interrupted on 26 December 2026

The corrected full-system SRH-Adam baseline (`run-d5f685405ccd`) stopped at sandbox startup after 8,885 Gemini tokens. No generated tests, reference tests or experiments ran. Neither ablation variant started. There is no Stage 3 accuracy score or comparison. The Stage 2 results below remain unchanged. See the [recovery status](FINAL_VERIFICATION_REPORT.md#stage-3-recovery-26-december-2026).

## Hard benchmark · genuine Gemini results, 25 December 2026 (stage 2 of the budgeted plan)

Model `gemini-3.5-flash-lite`, free tier, one attempt per condition, cache off. Every condition received the same PDF and interface contract. Scores come from the hidden reference suites (8 tests each, including the trap tests) executed in Docker. No 429 or 503 errors occurred.

| Task | A · single prompt | B · self-test + repair | C · full ReproForge |
|---|---|---|---|
| `hard_srh_adam` | **8/8** · 1,805 tok · 3.5 s | **8/8** · 1,757 tok · 5.1 s | **8/8** · 14,525 tok · 26 s · run `run-6b931472cf80` *partial* |
| `hard_centered_rms_norm` | **8/8** · 1,461 tok · 3.2 s | **8/8** · 1,472 tok · 4.5 s | **8/8** · 15,613 tok · 26 s · run `run-b470e726baf9` *partial* |
| **Total** | **16/16 · 3,266 tok** | **16/16 · 3,229 tok** | **16/16 · 30,138 tok** |

**Finding: on these tasks the hard benchmark did not separate the conditions.** The tasks themselves are discriminating: the textbook form scores 4/8. But this model read the variant mathematics correctly from a single prompt, trap tests included. C cost about 9× the tokens of A and gave no correctness advantage.

**What happened inside C (from the run records):**

- **SRH-Adam:**
  - C's own frozen test `test_first_update_size_claim` was defective and could never pass: it asserts `isclose(sqrt(1 - 0.999), 0.707)`.
  - Repair 1 then changed the *correct* `1 - beta2^(t/2)` into the textbook `1 - beta2^t` to satisfy that test. The test-tuning guard checks interfaces and defaults, not formulas, so it did not stop this. Repair 2 reverted it.
  - The test failed in every execution, but the set of failing tests differed between runs. The "same tests still fail → independent review" rule compares exact sets, so no review ever happened.
  - The claim ended *partially supported*, although the final code passes all 8 hidden tests.
- **Centered RMS norm:**
  - C's test compared a `(4, 6)` output with a `(6,)` vector, a shape mismatch that `assert_allclose` rejects.
  - The new shape rule correctly sent it to independent review first, but the reviewer wrongly confirmed the test. The claim ended *partially supported*; the final code passes all 8 hidden tests.

The generated tests caused two partial verdicts despite passing hidden suites. Later safeguards were checked offline. Their live effect remains unknown because the corrected Stage 3 baseline stopped before execution. See [the verification report](FINAL_VERIFICATION_REPORT.md) and [recorded evidence](DEMO_EVIDENCE.html).

### Design and offline validation

**Why a new benchmark.** On Adam, focal loss and attention every condition scored 24/24 (below), because a model can write those textbook components from memory without reading the paper. That benchmark cannot tell the conditions apart.

**Design.** Four components that each *deliberately differ* from a well-known method in a documented way. An implementation recalled from memory fails specific hidden "trap" tests, while a faithful reading of the paper passes them. Each PDF is labelled as a synthetic variant.

| Task | Variant (what the paper says) | Textbook trap | Unspecified detail |
|---|---|---|---|
| `hard_srh_adam` | second-moment correction `1 - beta2^(t/2)`; epsilon **inside** the square root | Adam: `1 - beta2^t`, epsilon outside | value of epsilon |
| `hard_asym_focal` | separate `gamma_pos`/`gamma_neg`, negatives use `max(p - margin, 0)`, alpha 0.5 | symmetric focal loss, alpha 0.25 | clipping of p = 0 or 1 |
| `hard_distance_attention` | scores divided by `tau * sqrt(d_k)` minus `slope * abs(i - j)` | scaled dot-product attention | fully masked query |
| `hard_centered_rms_norm` | `(x - mu) / (rms + eps)` with eps = 1e-3 **outside** the root | LayerNorm: `sqrt(var + eps)` | axis for >2-D inputs |

**Fairness.** Every condition receives the same PDF and the same interface contract (module, function, signature, defaults); nothing else. The hidden reference tests (8 per task) and the validation solutions are never shown to any condition. No reference test depends on a task's unspecified detail.

**Offline validation in the real Docker sandbox** (`benchmarks/hard/validate.py`, no model calls):

| Task | Faithful implementation | Textbook implementation | Tests the textbook fails |
|---|---|---|---|
| `hard_srh_adam` | **8/8** | 4/8 | first step (square-root horizon), epsilon inside the root, 3-step trajectory, tiny-gradient bound |
| `hard_asym_focal` | **8/8** | 4/8 | easy negatives cost 0, positive term, shifted negative term, reductions |
| `hard_distance_attention` | **8/8** | 4/8 | distance decay, temperature, hand-computed 2×2, masking with a slope |
| `hard_centered_rms_norm` | **8/8** | 4/8 | small-variance row, moderate spread, hand values, affine parameters |

Every declared trap test fails on the textbook form, the faithful form passes everything, repeated runs are identical, and every equation survives PDF text extraction. The textbook score of 4/8 is a ceiling for an implementation written from memory.

**Conditions and measures (see the Gemini plan in [FINAL_VERIFICATION_REPORT.md](FINAL_VERIFICATION_REPORT.md) §N; stage 2 ran on two of the four tasks, results above):**

- A: single prompt. B: self-tests generated from the code plus bounded repair. C: full ReproForge.
- Ablations of C: no repair (`max_repair_iterations=0`) and no experiments (`max_experiments=0`). Removing independent verification is condition B.
- Measures: hidden reference pass rate, **trap-test pass rate**, claim coverage with executed evidence, whether the unspecified detail was recorded as an assumption, repairs, tokens and time.
- Results will be reported as measured, including if C performs no better than A.

The offline reference provider cannot be used for these tasks. It now refuses variant papers instead of running its textbook implementation (see the report, §E).

## Genuine Gemini benchmark · 24 December 2026 (live model, kept separate from scripted results)

Full details are in [GEMINI_VALIDATION_REPORT.md](history/GEMINI_VALIDATION_REPORT.md). Raw data: `verification/benchmark-results/gemini-live-20261224.json` in private storage.

Setup: model `gemini-3.5-flash-lite`; the same PDF and the same interface-contract text for all conditions; cache off; one attempt per condition; scored with 8 independent reference tests per paper in Docker.

| Paper | A · single prompt | B · self-tests + debug | C · full ReproForge |
|---|---|---|---|
| Adam | 8/8 · 2,300 tok · 4 s | 8/8 · 2,075 tok · 5 s | 8/8 · 16,785 tok · 58 s |
| Attention | 8/8 · 1,860 tok · 4 s | 8/8 · 1,838 tok · 5 s | 8/8 · 11,909 tok · 24 s |
| Focal loss | 8/8 · 2,074 tok · 10 s | 8/8 · 2,006 tok · 9 s | 8/8 · 12,326 tok · 45 s (a first attempt failed on a provider 503) |
| **Total** | **24/24 · 6,234 tok** | **24/24 · 5,919 tok** | **24/24 · 41,020 tok** |

**There is no reference-score advantage for C on these three well-known components.** C costs about 6.6× the tokens of A. What C adds is claim-level evidence: page-grounded claims, frozen independent tests, verdicts and experiments. For C's runs, the share of claims with executed evidence was 3/3 for Adam, 0/3 for attention (its own tests didn't collect, so all claims were inconclusive) and 2/2 for focal loss. The ablation was not run, because every condition already scores 8/8 and an ablation could not show a difference. Gemini usage for the whole validation phase was 208,739 tokens, with no 429 responses (239,092 including the two verification attempts of the final reliability pass, which were not benchmark runs).

## What was measured on 23 December 2026 (historical record)

**No new Gemini generations on that date. Zero new Gemini tokens.** The execution shell could not resolve `generativelanguage.googleapis.com`. Google lists [Gemini 3.5 Flash-Lite on its pricing page](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite), including free-tier input and output. Account access, current quota and generation availability remain unknown. No billing change was made.

The following checks used original evidence copied to temporary storage.

- The current understanding agent matched three stored Gemini cache keys and validated each structured response with a zero-token budget. Recorded input plus output was 2,988 for Adam, 2,424 for focal loss and 1,785 for attention. All three lookups recorded cache hits and zero new usage. The sum of 7,197 is prior response size, not a new generation.
- The older focal-loss evidence had one module-level skip and seven missing-test errors. Its four historical contradictions were invalid. Applying the current verdict rules to those records produced four `inconclusive` verdicts. This re-evaluation does not change the saved database or ZIP and does not establish a repaired implementation.
- A scripted reviewer fixture exercised the deliberately incorrect assertion `square(3) == 6`. It checked that the verifier receives test evidence without implementation source and rejects missing, renamed or unsafe amendments. Live reviewer judgment and Docker execution of the corrected test remain pending.

## Historical Gemini runs

The four demo IDs below were verified against a copy of the SQLite database and the ZIPs. The older Adam and held-out LayerNorm entries are supported by console logs only. These are separate runs on small benchmark PDFs. The 15-page paper appears in the context measurement separately.

| Paper and evidence | Status | Tests | Experiments completed | Tokens |
|---|---|---|---:|---:|
| Adam · `gemini_adam_run3.txt` | completed | 5/5 passed | 2 | 20,055 |
| Adam · `run-98e1e69a3fac` | completed | 6/6 passed | 2 | 13,179 |
| Held-out LayerNorm · `gemini_layernorm_run2.txt` | completed | 7/7 passed | 1 | 7,726 |
| Focal loss · `run-7dbfd575c7e9` | partial | 0 executed assertions | 0 | 8,721 |
| Focal loss · `run-a529d28a6bbe` | partial | generated test file rejected for invalid syntax | 0 | 3,087 |
| Scaled dot-product attention · `run-5d0e70a16d74` | partial | 4/6 passed | 0 | 12,019 |

The second Adam run used 6,094 prompt and 7,085 output tokens. Its total is 6,876 lower than the earlier run, a 34.3% decrease. The runs differed in test count and model calls, so this is an observed difference across two examples. It does not isolate the effect of one optimization. Both experiments studied sensitivity. Neither was a valid replication of a published metric.

The second focal-loss log records a cache hit worth 2,424 prior tokens. The attention run had a recorded independent review and two implementation repair attempts. The scaling and extreme-magnitude tests still failed. Review those inputs and shape assumptions before interpreting the failures as evidence about the paper.

`benchmarks/gemini_compat.json` records a successful historical connectivity check, seven schema successes and one failed attempt among eight attempts. `context_measurement.json` records the 15-page Adam understanding prompt shrinking from 15,226 to 4,353 tokens (71.4%). The short Adam prompt grew from 1,132 to 1,181. These are prompt counts, separate from end-to-end usage.

## Historical offline comparison · 22 December 2026

[Raw results](benchmarks/benchmark_offline_reference.json) · [Original tables](benchmarks/benchmark_offline_reference.md)

A generates a single draft. B adds implementation-derived characterization tests and debugging. C runs the complete workflow with independent paper-derived tests. The provider was `offline_reference`, a scripted knowledge base, and all arms consumed zero model tokens.

| Scenario | A | B | C |
|---|---:|---:|---:|
| Clean, all three algorithms | 24/24 | 24/24 | 24/24 |
| Adam with injected defect | 6/8 | 6/8 | 8/8 |
| Focal loss with injected defect | 5/8 | 5/8 | 8/8 |
| Attention with injected defect | 7/8 | 7/8 | 8/8 |
| Injected defects combined | 18/24 | 18/24 | 24/24 |
| Seeded bugs detected among 20 reference-detectable bugs | 0/20 | 1/20 | 20/20 |

C repaired each injected first draft once. One of 21 seeded bugs was excluded because reference tests did not detect it. A has no detection step. The developer supplied the reference implementations, bugs and reference tests. These results exercise workflow mechanics. They do not measure generalization, third-party validation or Gemini performance.

## Pending live checks

The original WSL guide is archived in the local rollback ZIP. The current verification script is `windows-native/backend/scripts/verify_gemini.py`. It requires a configured native environment, working Docker, an independently confirmed free-tier project, remaining quota, and explicit authorization for live requests. The archived console logs referenced above are now in `backend/logs/`.

The confirmation variable is an operator assertion. It cannot read billing status. The command checks model metadata, runs focal loss and attention using a new isolated store, checks an attention cache hit, and asks the verifier to correct the bad square assertion. Docker must then pass the corrected test on squaring and fail it on doubling. The final comparison uses Adam only, one attempt per condition, cache disabled, eight reference tests, up to two repairs in B and C and one experiment in C. A and B receive a supplied interface. C infers requirements from the paper. Review interface mismatches before comparing scores.

The script prints a private temporary evidence directory. Retain its `live.jsonl`, database and packages locally before temporary storage is reclaimed. Source strings in the JSON are untrusted. `C_pipeline` and `benchmark_C` refer to the same generation. Count C once. A partial run remains partial even if the script completes. Inspect the evidence for actual executions, skips and errors. A 429 or failed Gemini workflow stops the sequence. No ablation was launched because remaining quota could not be established.
