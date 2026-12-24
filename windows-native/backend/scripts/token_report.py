"""Per-task token/latency table from a run package (results/llm_calls.json). Usage: token_report.py <pkg.zip> [label]"""
import json
import sys
import zipfile
from collections import defaultdict

z = zipfile.ZipFile(sys.argv[1])
calls = json.loads(z.read("results/llm_calls.json"))
rep = json.loads(z.read("report/report.json"))
by = defaultdict(lambda: {"attempts": 0, "ok": 0, "in": 0, "out": 0, "sec": 0.0})
for c in calls:
    b = by[c["task"]]
    b["attempts"] += 1
    b["ok"] += bool(c["ok"])
    b["in"] += c.get("prompt_tokens") or 0
    b["out"] += c.get("output_tokens") or 0
    b["sec"] += c.get("latency_s") or 0
print(f"run status={rep['run_status']} tests={rep['summary']['tests_passed']}/{rep['summary']['tests_total']} claims={rep['summary']['claims_total']} "
      f"experiments_completed={rep['summary']['experiments_completed']} repairs={rep['summary']['repair_iterations_used']} "
      f"amendments={len(rep['test_amendments'])}")
print(f"{'task':22s}{'attempts':>9s}{'ok':>4s}{'prompt':>9s}{'output':>9s}{'sec':>8s}")
for t, b in by.items():
    print(f"{t:22s}{b['attempts']:9d}{b['ok']:4d}{b['in']:9d}{b['out']:9d}{b['sec']:8.1f}")
tin, tout = sum(b["in"] for b in by.values()), sum(b["out"] for b in by.values())
print(f"{'TOTAL':22s}{sum(b['attempts'] for b in by.values()):9d}{sum(b['ok'] for b in by.values()):4d}{tin:9d}{tout:9d}{sum(b['sec'] for b in by.values()):8.1f}   total tokens={tin + tout}")
