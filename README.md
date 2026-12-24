# ReproForge AI | PS15

ReproForge reads a paper, identifies claims, generates an implementation and independent tests, and packages the evidence. The scope is a CPU-friendly component. An optimizer update alone cannot establish a paper's training accuracy.

## Start on Windows

**Use `windows-native/backend` for development.** Double-click `windows-native/Start-ReproForge.cmd` and keep its window open. From PowerShell in this folder you can also run

```powershell
.\windows-native\Start-ReproForge.cmd
```

Open [API docs](http://127.0.0.1:8000/docs) or [health](http://127.0.0.1:8000/api/v1/health). The frontend origin is `http://localhost:5173`. The launcher starts only the backend. Stop it with Ctrl+C before running another server or smoke test.

The default is a scripted offline provider for Adam, focal loss and attention. Docker Desktop and the sandbox image are required for generated code. Start Docker Desktop first; if it isn't running, health shows `sandbox.available=false` and the Docker tests skip. Never run Python from a reproduction package on the host. The [Windows guide](windows-native/README.md) covers installation, the sandbox, demo inputs, tests and optional Gemini configuration.

## Status, 24 December 2026

- **Backend frozen** after the final reliability pass ([report §8](GEMINI_VALIDATION_REPORT.md)): the verification agent now gets the exact sandbox libraries, missing-library imports are caught before tests freeze, `tests/conftest.py` is framework-owned, and invalid tests make claims `inconclusive`. Two live attempts: focal loss completed (3/3 supported); LayerNorm partial. Totals: 22 Gemini workflow runs, 239,092 tokens, no quota errors.
- **Offline suite:** 258 passed, 1 skipped, 0 failed of 259, with real Docker.
- **Live HTTP checks:** 9/9.
- **Genuine Gemini validation:** done with `gemini-3.5-flash-lite`: 20 workflow runs plus probes, 208,739 tokens, no quota errors. Adam and attention completed with all claims supported. The held-out LayerNorm run and focal loss ended partial on defects in Gemini-written tests, and were reported honestly. The independent reviewer and evidence-based repair passed live controls.
- **Benchmark:** with the interface supplied, A, B and C all score 24/24. C costs about 6.6× the tokens and adds claim-level evidence, not accuracy.
- **Details:** see the [Gemini validation report](GEMINI_VALIDATION_REPORT.md).

Gemini mode (only with a free-tier key, which is read from `backend/.env`):

```powershell
$env:RF_FREE_TIER_CONFIRMED = "1"
.\windows-native\Start-ReproForge.cmd --gemini
```

## Verify

Double-click `windows-native/Verify-ReproForge.cmd`, or run it from PowerShell. It runs the full offline suite through the launcher and writes `windows-native/verification/reports/<timestamp>/`, containing `SUMMARY.txt` (every skipped or failed test by name), `junit.xml`, the full output and the Docker state. No Gemini request is made. The latest result is **258 passed, 1 skipped, 0 failed of 259** with Docker running (`windows-native/verification/reports/20261224-180603/`). See the [offline verification report](OFFLINE_VERIFICATION_REPORT.md).

```powershell
.\windows-native\Verify-ReproForge.cmd
py -3.13 -I -S -B .\windows-native\verification\live_checks.py   # live HTTP + Docker checks, port 8000 must be free
```

On the first start after this update, the native database migrates to schema `0002`. That revision adds one index allowing at most one active run per project.

## Where things live

| Location | Purpose |
|---|---|
| `windows-native/backend/` | Active application, tests, migrations, scripts, sandbox, benchmark inputs and its separate private storage |
| `windows-native/` | Windows launcher, dependency audit and [migration record](windows-native/MIGRATION_REPORT.md) |
| `backend/` | Local dependencies, private settings, historical results and rollback archive. Keep this folder on the original PC. |
| `backend/logs/`, `backend/reports/` | Historical run transcripts and dated test results |
| `backend/storage/`, `backend/demo_output/` | Original SQLite files, uploads, preserved results and the four original demo packages |
| `backend/benchmarks/results/` | Saved benchmark and model measurements |

The launcher uses `backend/.venv` for first-time local package staging when there is no dedicated native environment. Opt-in Gemini mode can read `backend/.env`. Never share the whole project folder. Use the clean installation instructions for a new PC. Review any files intended for publication.

## Project guide

- [Genuine Gemini validation, 24 December](GEMINI_VALIDATION_REPORT.md)
- [Offline verification report, 24 December](OFFLINE_VERIFICATION_REPORT.md)
- [Remaining work and verification](BACKEND_REMAINING_WORK.md)
- [API documentation](API_DOCUMENTATION.md) and [frontend integration](FRONTEND_INTEGRATION.md)
- [Benchmark results](BENCHMARK_RESULTS.md) and [two-minute demo](DEMO_SCRIPT.md)

## Historical preview on the original PC

Stop the API first. After the standard first launch on this PC, the following PowerShell check uses the bundled Python interpreter and the isolated package cache. It reads temporary copies of the archived results. Omit the final `--check` to keep the read-only preview open for the demo. It occupies port 8000 and cannot accept new runs.

```powershell
$python = "$env:ProgramFiles\MySQL\MySQL Workbench 8.0 CE\swb\shell\lib\Python3.13\python.exe"
$lock = (Get-FileHash .\windows-native\backend\requirements.windows.lock.txt).Hash.Substring(0,16).ToLowerInvariant()
$packages = "$env:LOCALAPPDATA\ReproForge\native-packages\$lock"
& $python -I -S -B -X utf8 -c "import sys,os,site,runpy,pathlib; dll=os.add_dll_directory(str(pathlib.Path(sys.executable).parents[2]/'bin')); site.addsitedir(sys.argv.pop(1)); sys.path.insert(0,str(pathlib.Path('windows-native/backend').resolve())); runpy.run_path('backend/scripts/archive_preview.py',run_name='__main__')" $packages --check
```

Open the [archived Adam report](http://localhost:8000/api/v1/runs/run-98e1e69a3fac/report?format=html). The historical focal-loss contradictions are invalid. See the benchmark notes.

## Local rollback

`backend/legacy-source.zip` holds the previous source tree, original setup files and pre-cleanup documents. Its SHA-256 is `F53942CF3FF107D4D69F9A51D8E8CFFE9586D23DBED159266A45060153206968`. Extract into a **new empty folder** for inspection. Paths inside are relative to the project root. The six retired native helper copies were byte-identical to `backend/scripts/{check_imports,check_sympy,inspect_pkg,show_run,list_models,archive_preview}.py` in that archive. Secrets, environments, databases and run evidence stay outside the ZIP. Legacy checkpoints do not load in the Windows engine.
