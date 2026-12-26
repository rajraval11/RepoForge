"""Validate the hard benchmark WITHOUT any model call (real Docker sandbox):

1. render each task's PDF and check that every equation survives text extraction;
2. run the hidden reference suite against the faithful implementation: it must pass completely;
3. run it against the textbook implementation: every declared trap test must fail (otherwise the task cannot tell
   reading the paper from recalling the known method);
4. run it twice on the faithful implementation: results must be identical (determinism).

    py -3.13 -I -S -B verification\\run_script.py benchmarks\\hard\\validate.py
"""
from __future__ import annotations

import json
import sys

from benchmarks.common import evaluate_with_reference, save_json, setup_isolated_storage

setup_isolated_storage("rf-hard-validate-")

from app.config import get_settings  # noqa: E402
from app.services.pdf_parser import normalize_ws, parse_pdf  # noqa: E402
from app.services.sandbox import DockerSandbox  # noqa: E402

from benchmarks.make_papers import render  # noqa: E402
from benchmarks.hard.solutions import FAITHFUL, TEXTBOOK  # noqa: E402
from benchmarks.hard.tasks import BANNER, TASKS  # noqa: E402


def main() -> int:
    sb = DockerSandbox(get_settings())
    if not sb.check().get("available"):
        print("Docker sandbox unavailable", file=sys.stderr)
        return 2
    report, ok_all = {}, True
    for name, task in TASKS.items():
        pdf = render(name, {**task, "banner": BANNER})
        text = normalize_ws(" ".join(p.text for p in parse_pdf(pdf.read_bytes()).pages))
        eqs = [t for page in task["pages"] for kind, t in page if kind == "e"]
        missing_eqs = [e for e in eqs if normalize_ws(e) not in text]
        good = evaluate_with_reference(sb, name, FAITHFUL[name])
        again = evaluate_with_reference(sb, name, FAITHFUL[name])
        trap = evaluate_with_reference(sb, name, TEXTBOOK[name])
        traps_not_failing = sorted(set(task["trap_tests"]) - set(trap["failed_tests"]))
        ok = (not missing_eqs and good["passed"] == good["total"] > 0 and again["failed_tests"] == good["failed_tests"]
              and not traps_not_failing)
        ok_all &= ok
        report[name] = {"ok": ok, "pdf": pdf.name, "equations": len(eqs), "equations_missing_from_pdf_text": missing_eqs,
                        "faithful": f"{good['passed']}/{good['total']}", "faithful_failed": good["failed_tests"],
                        "deterministic": again["failed_tests"] == good["failed_tests"],
                        "textbook": f"{trap['passed']}/{trap['total']}", "textbook_failed": trap["failed_tests"],
                        "declared_traps": task["trap_tests"], "declared_traps_not_failing": traps_not_failing}
        print(f"{'OK  ' if ok else 'FAIL'} {name}: faithful {report[name]['faithful']}, textbook {report[name]['textbook']} "
              f"(fails {len(trap['failed_tests'])}: {', '.join(trap['failed_tests'])})", flush=True)
    path = save_json("hard-benchmark-validation.json", report)
    print(json.dumps({"all_ok": ok_all, "saved": str(path)}))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
