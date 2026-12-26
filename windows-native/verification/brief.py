"""Compact view of the latest gemini_live record for a step: status, tokens, tests, claims, experiments, repairs, problems."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import EVIDENCE  # noqa: E402

log = EVIDENCE / "live.jsonl"
rows = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
r = [x for x in rows if x["step"] == sys.argv[1]][-1]
llm = r.get("llm") or {}
print(f"{r['step']} run={r.get('run_id')} status={r.get('status')} error={(r.get('error') or {}).get('message')}")
print(f"  wall={r.get('wall_seconds')}s tokens(prompt+output)={llm.get('prompt_tokens', 0) + llm.get('output_tokens', 0)} "
      f"attempts={llm.get('attempts')} failed_attempts={llm.get('failed_attempts')} cache_hits={llm.get('cache_hits')}")
print(f"  by_agent={json.dumps(llm.get('by_agent'))}")
u = r.get("understanding") or {}
print(f"  understanding: algo={u.get('algorithm_id')} claims={u.get('claims')} eq={u.get('equations')} components={u.get('components')} missing={u.get('missing_details')}")
print(f"  tests={r.get('tests')} failing={r.get('failing_tests')}")
for c in r.get("claims") or []:
    print(f"  claim {c['id']}: {c['verdict']} [{c['evidence']}] {c['statement'][:90]}")
for e in r.get("experiments") or []:
    print(f"  exp {e['id']}: {e['status']} comparison={e['comparison']} {e['conclusion'][:150]}")
print(f"  assumptions={r.get('assumptions')}")
print(f"  repairs={r.get('repairs')}")
print(f"  amendments={r.get('test_amendments')} reviews={[(x[0], x[1]) for x in r.get('test_reviews') or []]}")
print(f"  diagnoses={[d[0] for d in r.get('diagnoses') or []]} mutation={r.get('mutation_score')} files={r.get('files')}")
ref = r.get("reference") or {}
print(f"  reference: executable={ref.get('executable')} {ref.get('passed')}/{ref.get('total')} failed={ref.get('failed_tests')}")
print(f"  zip_ok={r.get('zip_ok')} invariant_problems={r.get('invariant_problems')} test_authors={r.get('test_authors')}")
