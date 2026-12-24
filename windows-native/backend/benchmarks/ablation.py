"""Ablation of condition C components (fault-injected first draft, so the repair loop matters).

Variants: full | no repair (max_repair_iterations=0) | no experiments (max_experiments=0).
Removing independent verification entirely is condition B in evaluate.py.

    python -m benchmarks.ablation [--papers adam,focal_loss,attention]
"""
from __future__ import annotations

import argparse
import sys

from .common import DEV_PAPERS, HERE, evaluate_with_reference, save_json, setup_isolated_storage

STORAGE = setup_isolated_storage("rf-ablation-")

from app.config import get_settings  # noqa: E402
from app.database.session import init_db  # noqa: E402
from app.services.llm_client import make_llm  # noqa: E402
from app.services.sandbox import DockerSandbox  # noqa: E402

from .evaluate import run_c  # noqa: E402

VARIANTS = {"full": {}, "no_repair": {"max_repair_iterations": 0}, "no_experiments": {"max_experiments": 0}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default=",".join(DEV_PAPERS))
    a = ap.parse_args()
    s = get_settings()
    s.offline_fault_injection = s.resolved_provider == "offline"
    s.llm_cache = False
    init_db()
    sb = DockerSandbox(s)
    if not sb.check().get("available"):
        print("Docker sandbox unavailable", file=sys.stderr)
        return 2
    rows = []
    for algo in a.papers.split(","):
        for name, budget in VARIANTS.items():
            c = run_c(algo, budget)
            ev = evaluate_with_reference(sb, algo, c["sources"]) if c["sources"] else {"pass_rate": 0.0, "passed": 0, "total": 0, "executable": False}
            rows.append({"paper": algo, "variant": name, "status": c["status"], "ref_pass_rate": ev["pass_rate"],
                         "ref_passed": ev["passed"], "ref_total": ev["total"], "claims": len(c["claims"]),
                         "claims_supported": sum(x["verdict"] == "supported" for x in c["claims"]),
                         "claims_contradicted_or_partial": sum(x["verdict"] in ("contradicted_under_tested_conditions", "partially_supported") for x in c["claims"]),
                         "experiments_completed": sum(e["status"] == "completed" for e in c["experiments"]),
                         "assumptions_investigated": sum(x["status"] == "investigated" for x in c["assumptions"]),
                         "repairs": c["usage"].get("repair_iterations"), "seconds": round(c["wall_seconds"], 1)})
            print(rows[-1], flush=True)
    provider = make_llm(s).provider
    save_json(f"ablation_{provider}.json", {"provider": provider, "fault_injection": s.offline_fault_injection, "rows": rows})
    lines = ["| paper | variant | status | ref pass | claims supported/total | contradicted or partial | experiments | assumptions investigated | repairs | s |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['paper']} | {r['variant']} | {r['status']} | {r['ref_passed']}/{r['ref_total']} | {r['claims_supported']}/{r['claims']} | "
                     f"{r['claims_contradicted_or_partial']} | {r['experiments_completed']} | {r['assumptions_investigated']} | {r['repairs']} | {r['seconds']} |")
    from .common import RESULTS
    (RESULTS / f"ablation_{provider}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
