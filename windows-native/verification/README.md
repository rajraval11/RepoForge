# Verification tools

For a normal local demo, follow the [project setup](../../README.md). This directory holds development utilities. None is required to open the recorded demo.

| Goal | Entry point |
|---|---|
| Run the offline suite | From the repository root, run `.\windows-native\Verify-ReproForge.cmd`. Docker and the sandbox image are needed for isolation checks. Read the skipped count in the report. |
| Run selected tests | From `windows-native`, run `.\.venv\Scripts\python.exe -I -B verification\pytest_subset.py tests/integration/test_public_access.py -q` after installing the Windows lock. |
| Inspect HTTP checks or migrations | See [live_checks.py](live_checks.py) and [verify_migration_0002.py](verify_migration_0002.py). Use a separate test environment. |
| Read local records | [inspect_runs](inspect_runs/) contains the read-only scripts for sources, test records and provider steps. Some require the private evidence store and will have no data on a new checkout. |
| Understand prior Gemini trials | Read the [benchmark report](../../docs/BENCHMARK_RESULTS.md). The live harness can send requests and consume API quota. It is separate from offline verification. |

Treat run logs and generated files as private. Do not run model-generated Python on the host.
