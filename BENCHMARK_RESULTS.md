# Benchmarks and scientific evidence

## Genuine Gemini benchmark · 24 December 2026 (live model, kept separate from scripted results)

Full details are in [GEMINI_VALIDATION_REPORT.md](GEMINI_VALIDATION_REPORT.md). Raw data: `windows-native/backend/benchmarks/results/gemini-live-20261224.json`.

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

`backend/benchmarks/results/gemini_compat.json` records a successful historical connectivity check, seven schema successes and one failed attempt among eight attempts. `context_measurement.json` records the 15-page Adam understanding prompt shrinking from 15,226 to 4,353 tokens (71.4%). The short Adam prompt grew from 1,132 to 1,181. These are prompt counts, separate from end-to-end usage.

## Historical offline comparison · 22 December 2026

[Raw results](backend/benchmarks/results/benchmark_offline_reference.json) · [Original tables](backend/benchmarks/results/benchmark_offline_reference.md)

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
