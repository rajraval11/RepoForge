# ReproForge AI | Two-minute demo

Open [DEMO_EVIDENCE.html](DEMO_EVIDENCE.html) from the project folder in a browser. It uses recorded Gemini results and needs no server, key or internet. Keep the project folders together so the five PDF links work. The page opens with LayerNorm expanded.

For a live walkthrough, start Docker Desktop and the normal application before presenting. Check that the application shows **Docker ready** and **Offline reference**. Use [adam.pdf](../windows-native/backend/benchmarks/papers/adam.pdf). Keep the evidence page open in a second tab. If Docker is unavailable, use the recorded walkthrough for the full two minutes.

## 0:00–0:15 | The problem

“AI can produce plausible code from a paper. How do we know which claims the code actually implements? ReproForge links a passage in the paper to a test, a code version and the observed result.”

## 0:15–0:45 | Show the workflow

**If Docker is ready**, upload Adam, select **Start Run** and point to the activity stream.

“This live walkthrough uses a scripted offline provider. The tests are frozen before the implementation is written. Docker runs the checks with no network and limited resources. The system can then repair code or flag a defective test.”

**If presenting the recording**, open LayerNorm’s source PDF and show page 1, then return to the evidence page.

“These are results from a recorded Gemini run. The paper says each example should have zero mean and unit variance before the affine transform. We can follow that statement into the independent tests.”

## 0:45–1:15 | Trace the evidence

If the live run has finished, show a claim in Visual Explorer, followed by the component-level report and ZIP option. Switch to the recorded LayerNorm row. Point to the linked test names.

“Gemini completed four of five component runs. These counts separate test cases from experiments. Attention passed six cases, but its experiment imported an unavailable library, so the workflow reported a partial result.”

## 1:15–1:45 | Explain what the benchmark found

Scroll to the hidden-test results.

“We changed two standard formulas and gave each approach the same paper and interface. All three passed sixteen hidden checks. Our system used about nine times the tokens. Its independent tests also made two mistakes, visible in the partial verdicts. Recording those mistakes lets us investigate where verification breaks down.”

## 1:45–2:00 | Close

“What we deliver is an inspectable component implementation, with the paper evidence, assumptions, code and tests together. A supported claim here only covers what we executed. Reproducing full training results is outside this demo.”

## If judges ask

- **What was measured?** The five recorded runs passed 38 generated cases across 34 tests. The separate benchmark used 16 hidden checks per approach. These are different evaluations.
- **What happened to the ablation?** Docker was unavailable before the corrected baseline could execute. Neither variant ran. We have no comparison to report.
- **Can the verifier itself be wrong?** Yes. The RMS-norm test expected an incompatible shape. The subsequent safeguards have offline coverage and still need live validation.
- **Were real API calls used?** Yes, in the recorded evaluation. Opening this page and presenting the offline walkthrough consume no Gemini tokens.
