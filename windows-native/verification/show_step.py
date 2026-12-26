"""Pretty-print the latest gemini_live.py record(s) for a step prefix (no secrets are ever stored there)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import EVIDENCE  # noqa: E402

log = EVIDENCE / "live.jsonl"
prefix = sys.argv[1] if len(sys.argv) > 1 else ""
rows = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
for r in [r for r in rows if r["step"].startswith(prefix)][-int(sys.argv[2]) if len(sys.argv) > 2 else -1:]:
    r.pop("sources", None)
    r.pop("llm_tasks", None)
    print(json.dumps(r, indent=1, default=str)[:7000])
