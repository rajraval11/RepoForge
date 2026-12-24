# ReproForge benchmark (offline_reference, scripted-reference-kb, 2026-12-22)

> PROVIDER = offline reference (scripted knowledge base, NOT an LLM). These numbers validate the pipeline's mechanics (grounding, sandboxing, independent tests, diagnosis, repair loop, experiments) on three algorithms whose reference knowledge was written together with the tests. They are NOT evidence that ReproForge generates better code than a language model: in 'clean' scenarios every condition receives the same correct draft, and in 'fault' scenarios the first draft contains a known injected defect. The informative differences are (1) whether a defect is detected and repaired without a human and (2) whether bugs seeded into an implementation are detected by independently derived tests versus tests derived from the implementation itself. The held-out paper cannot be evaluated offline. Reference tests and seeded bugs were written by the system developer, not by a third party.

## Scenario: clean

| paper | cond | executable | ref-test pass rate | claim verification rate | repairs | LLM calls | tokens | seconds |
|---|---|---|---|---|---|---|---|---|
| adam | A_single_prompt | True | 8/8 (100%) | n/a | 0 | 1 | 0 | 2.78 |
| adam | B_multi_agent_debug | True | 8/8 (100%) | n/a | 0 | 1 | 0 | 4.58 |
| adam | C_reproforge | True | 8/8 (100%) | 100% | 0 | 6 | 0 | 22.86 |
| focal_loss | A_single_prompt | True | 8/8 (100%) | n/a | 0 | 1 | 0 | 1.72 |
| focal_loss | B_multi_agent_debug | True | 8/8 (100%) | n/a | 0 | 1 | 0 | 4.25 |
| focal_loss | C_reproforge | True | 8/8 (100%) | 100% | 0 | 6 | 0 | 32.27 |
| attention | A_single_prompt | True | 8/8 (100%) | n/a | 0 | 1 | 0 | 2.08 |
| attention | B_multi_agent_debug | True | 8/8 (100%) | n/a | 0 | 1 | 0 | 4.68 |
| attention | C_reproforge | True | 8/8 (100%) | 100% | 0 | 6 | 0 | 22.42 |

## Scenario: fault

| paper | cond | executable | ref-test pass rate | claim verification rate | repairs | LLM calls | tokens | seconds |
|---|---|---|---|---|---|---|---|---|
| adam | A_single_prompt | True | 6/8 (75%) | n/a | 0 | 1 | 0 | 2.38 |
| adam | B_multi_agent_debug | True | 6/8 (75%) | n/a | 0 | 1 | 0 | 4.74 |
| adam | C_reproforge | True | 8/8 (100%) | 100% | 1 | 7 | 0 | 29.07 |
| focal_loss | A_single_prompt | True | 5/8 (62%) | n/a | 0 | 1 | 0 | 2.02 |
| focal_loss | B_multi_agent_debug | True | 5/8 (62%) | n/a | 0 | 1 | 0 | 5.12 |
| focal_loss | C_reproforge | True | 8/8 (100%) | 100% | 1 | 7 | 0 | 37.34 |
| attention | A_single_prompt | True | 7/8 (88%) | n/a | 0 | 1 | 0 | 1.68 |
| attention | B_multi_agent_debug | True | 7/8 (88%) | n/a | 0 | 1 | 0 | 3.73 |
| attention | C_reproforge | True | 8/8 (100%) | 100% | 1 | 7 | 0 | 25.19 |

## Detection of deliberately introduced implementation errors

Bugs counted only if the reference tests detect them (ground-truth detectable). A has no verification step.

| paper | seeded bugs | ground-truth detectable | A | B (self-tests) | C (independent tests) | C false alarm on correct code |
|---|---|---|---|---|---|---|
| adam | 7 | 7 | 0% | 0% | 100% | False |
| focal_loss | 7 | 7 | 0% | 14% | 100% | False |
| attention | 7 | 6 | 0% | 0% | 100% | False |

## Reproducibility across repeated runs of C

| run | repeats | identical sources/tests/experiments/verdicts | statuses |
|---|---|---|---|
| clean/adam | 2 | True | ['completed', 'completed'] |
| clean/focal_loss | 2 | True | ['completed', 'completed'] |
| clean/attention | 2 | True | ['completed', 'completed'] |
| fault/adam | 2 | True | ['completed', 'completed'] |
| fault/focal_loss | 2 | True | ['completed', 'completed'] |
| fault/attention | 2 | True | ['completed', 'completed'] |

## Held-out paper

- **layernorm_heldout**: skipped - the offline reference provider has no knowledge of this held-out paper by design; run with GEMINI_API_KEY to evaluate (no result is reported or invented)
