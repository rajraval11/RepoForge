"""Read-only: summarize every live.jsonl record written under the budgeted plan (UTF-8 file output).
    py -3.13 -I -S -B verification\\plan_results.py <out.json> [since ISO time]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import EVIDENCE  # noqa: E402

since = sys.argv[2] if len(sys.argv) > 2 else "2026-12-25T18:44:00"
rows = [json.loads(line) for line in (EVIDENCE / "live.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
rows = [r for r in rows if r.get("time", "") >= since]
ledger = [json.loads(line) for line in (EVIDENCE / "plan-ledger.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
out = []
for r in rows:
    llm = r.get("llm") or {}
    ref = r.get("reference") or {}
    item = {"step": r["step"], "model": r.get("model"), "run_id": r.get("run_id"), "paper": r.get("paper"),
            "status": r.get("status"), "error": (r.get("error") or {}).get("message") if isinstance(r.get("error"), dict) else r.get("error"),
            "wall_seconds": r.get("wall_seconds") or r.get("seconds"),
            "prompt_tokens": llm.get("prompt_tokens"), "output_tokens": llm.get("output_tokens"),
            "total_tokens": (llm.get("prompt_tokens") or 0) + (llm.get("output_tokens") or 0) if llm else None,
            "attempts": llm.get("attempts"), "failed_attempts": llm.get("failed_attempts"), "cache_hits": llm.get("cache_hits"),
            "llm_errors": llm.get("errors"), "tests": r.get("tests"), "failing_tests": r.get("failing_tests"),
            "claims": [(c["id"], c["verdict"]) for c in r.get("claims") or []] if isinstance(r.get("claims"), list) else r.get("claims"),
            "experiments": [(e["id"], e["status"], e["comparison"]) for e in r.get("experiments") or []],
            "repairs": len(r.get("repairs") or []), "repair_detail": r.get("repairs"),
            "amendments": len(r.get("test_amendments") or []), "reviews": r.get("test_reviews"),
            "files": sorted((r.get("files") or {}).keys()), "mutation_score": r.get("mutation_score"),
            "understanding": r.get("understanding"),
            "reference": {k: ref.get(k) for k in ("passed", "total", "failed_tests", "executable")} if ref else None,
            "invariant_problems": r.get("invariant_problems"), "zip_ok": r.get("zip_ok")}
    if r["step"].startswith("bench:") and r["step"].endswith(":summary"):
        item["rows"] = {c: {k: v for k, v in (row or {}).items() if k != "sources"} for c, row in (r.get("rows") or {}).items()}
    if r["step"] in ("model", "review_invalid_test"):
        item.update({k: r.get(k) for k in ("name", "supported_actions", "generate", "accepted", "reason", "controls",
                                          "positive_control", "negative_control", "amended_passes_on_correct",
                                          "amended_fails_on_wrong")})
    out.append(item)
Path(sys.argv[1]).write_text(json.dumps({"records": out, "ledger": ledger}, indent=1, default=str, ensure_ascii=False),
                             encoding="utf-8")
print(f"{len(out)} records, {len(ledger)} ledger rows")
