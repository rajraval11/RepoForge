"""Re-run packaged tests only inside the existing restricted Docker sandbox."""
import argparse
from pathlib import Path
from zipfile import ZipFile

from app.config import get_settings
from app.security.path_validation import normalize_relative_path
from app.services.sandbox import DockerSandbox
from app.services.test_runner import parse_junit


def read_inputs(path: Path, limit: int) -> dict[str, bytes]:
    files = {}
    with ZipFile(path) as package:
        for entry in package.infolist():
            if not entry.filename.startswith(("reproduction/", "tests/")) or entry.is_dir():
                continue
            name = normalize_relative_path(entry.filename)
            if name != entry.filename or name in files or not name.endswith(".py"):
                raise ValueError("Invalid or duplicate source path")
            limit -= entry.file_size
            if limit < 0:
                raise ValueError("Package exceeds sandbox input limit")
            files[name] = package.read(entry)
    if not any(n.startswith("tests/test") for n in files):
        raise ValueError("No packaged test suite")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    args = parser.parse_args()
    s = get_settings()
    files = read_inputs(args.package, s.sandbox_max_upload_bytes)
    result = DockerSandbox(s).execute(files, "pytest", {"paths": ["tests"]}, timeout=s.sandbox_exec_timeout)
    if result.infra_error or result.timed_out or result.oom_killed or "junit.xml" not in result.files:
        raise SystemExit("Sandbox execution incomplete")
    rows, collection_error = parse_junit(result.files["junit.xml"], [])
    counts = {k: sum(t.status == k for t in rows) for k in ("passed", "failed", "error", "skipped")}
    print(counts, "collection_error", collection_error)
    if result.exit_code != 0 or collection_error or not counts["passed"] or counts["failed"] or counts["error"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
