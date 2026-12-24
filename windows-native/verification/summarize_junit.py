"""Summarise a JUnit XML file: totals plus every skipped, failed and errored test by name. Skips are NEVER passes."""
import sys
import xml.etree.ElementTree as ET
from collections import Counter

root = ET.parse(sys.argv[1]).getroot()
cases, status = [], Counter()
for tc in root.iter("testcase"):
    st, msg = "passed", ""
    for ch in tc:
        if ch.tag in ("failure", "error", "skipped"):
            st, msg = {"failure": "failed", "error": "error", "skipped": "skipped"}[ch.tag], (ch.get("message") or "")
    status[st] += 1
    cases.append((st, f"{tc.get('classname')}::{tc.get('name')}", msg))
total = sum(status.values())
suites = Counter()
for st, name, _ in cases:
    suites[(name.split(".")[1] if name.startswith("tests.") else "other", st)] += 1
lines = [f"TOTAL {total}: {status['passed']} passed, {status['failed']} failed, {status['error']} errors, {status['skipped']} skipped",
         "", "By suite:"]
for suite in sorted({s for s, _ in suites}):
    lines.append(f"  {suite:12s} " + ", ".join(f"{st}={suites[(suite, st)]}" for st in ("passed", "failed", "error", "skipped")
                                               if suites[(suite, st)]))
for label in ("failed", "error", "skipped"):
    picked = [(n, m) for st, n, m in cases if st == label]
    lines += ["", f"{label.upper()} ({len(picked)}):"] + [f"  {n}  -- {m[:200]}" for n, m in picked] if picked else []
print("\n".join(lines))
sys.exit(0 if status["failed"] == status["error"] == 0 else 1)
