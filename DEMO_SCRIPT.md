# ReproForge AI · Two-minute demo (genuine Gemini evidence)

Every artifact shown here comes from a real Gemini generation executed in Docker on 24 December 2026. See [GEMINI_VALIDATION_REPORT.md](GEMINI_VALIDATION_REPORT.md). Two recorded runs are used, because live generations complete only some of the time (2 of 20 completed), and the video should not depend on luck. A live run is started on camera to show the system really runs.

## Before recording (about 5 minutes)

Start Docker Desktop first. Then, from the project root:

```powershell
# Window 1: browse the recorded harness evidence (read-only use; offline provider, no model calls)
$env:RF_VERIFY_STORAGE = "$PWD\windows-native\verification\gemini-evidence\storage"
py -3.13 -I -S -B .\windows-native\verification\serve_temp.py      # serves on http://localhost:8000
```

Open these tabs:

| Tab | URL |
|---|---|
| A · completed Adam report | http://localhost:8000/api/v1/runs/run-29f0bff1789e/report?format=html |
| B · Adam claims | http://localhost:8000/api/v1/runs/run-29f0bff1789e/claims |
| C · Adam experiments | http://localhost:8000/api/v1/runs/run-29f0bff1789e/experiments |
| D · Adam versions (frozen tests, amendment) | http://localhost:8000/api/v1/runs/run-29f0bff1789e/versions |
| E · test-tuning case (first Adam run) | http://localhost:8000/api/v1/runs/run-3a2b7595fd86/file?path=reproduction%2Fadam.py&version=2 |
| F · ZIP | http://localhost:8000/api/v1/runs/run-29f0bff1789e/download |

For the live segment, use a **second** terminal after stopping window 1, or record the live segment separately:

```powershell
$env:RF_FREE_TIER_CONFIRMED = "1"     # only for a confirmed free-tier key
.\windows-native\Start-ReproForge.cmd --gemini
```

The recorded HTTP recovery run `run-03b4219e514d` is stored in the launcher's own database and is served by this command: report at http://localhost:8000/api/v1/runs/run-03b4219e514d/report?format=html.

## Script

**0:00–0:15 · The question.** *Tab A.*
"When an AI turns a paper into code, how do we know it implemented the paper, and not just something that runs? ReproForge links every claim to the page it came from, to tests written before the code, and to results executed in an isolated sandbox."

**0:15–0:40 · Evidence before code.** *Tabs B and D.*
"Gemini read this Adam paper and extracted three claims with page quotations, five equations, and two details the paper leaves open: epsilon and the step size. A separate verification agent wrote the tests first. They were frozen before any code existed; the version history shows it. All five passed in Docker, so all three claims are supported."

**0:40–1:00 · Controlled experiments.** *Tab C.*
"For the two missing details, the system pre-registered experiments over three seeds. The step size changes the result materially; epsilon doesn't, within the tested range. The comparison flag is false, because we never claimed to reproduce the paper's original training protocol."

**1:00–1:25 · A failure we caught.** *Tab E.*
"On the first run, Gemini wrote a test with the wrong bound, and the repair agent quietly changed epsilon to zero to make that test pass. That's tuning to the test. We now reject any repair that moves a default or changes the interface, and send the test to an independent reviewer instead. Live runs also exposed tests that crash or need PyTorch. Those no longer count as evidence against a claim."

**1:25–1:45 · It runs live, and it's honest about cost.** *Switch to the launcher window: upload `benchmarks/papers/attention.pdf` in Swagger, start a run, show `/events` streaming.*
"Here is a live run streaming its stages. In our benchmark, Gemini Flash-Lite got all reference tests right even with a single prompt, at about a sixth of the tokens. So the full workflow earns its cost through evidence, not through extra accuracy on these well-known components."

**1:45–2:00 · Hand over the evidence.** *Tab F, then show the ZIP file list.*
"The package has the source, the frozen tests, the experiments, the logs and a report that lists its own limitations. Anyone can rerun the tests in the same locked-down sandbox."

## If something fails on camera

A live run ending `partial` is a valid outcome to show. Point at the verdicts: `not_tested` and `inconclusive` mean the system refused to claim more than its evidence supports. Never run files from the ZIP on the host.

---

## Previous archive-based demo (23 December, kept for reference)

The earlier script used the historical Adam run `run-98e1e69a3fac` through the read-only archive preview described in [README.md](README.md). That run used the same claims, frozen tests, one repair and two sensitivity experiments. The historical focal-loss contradictions it mentioned were later re-scored as inconclusive.
