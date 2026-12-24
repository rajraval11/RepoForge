"""Assumption registry: every missing/ambiguous detail, the interpretation chosen *before* running anything,
and (after experiments) its measured impact."""
from __future__ import annotations

import math

from ..schemas.assumption import Assumption

_RISK_ORDER = {"high": 0, "medium": 1, "low": 2}


def register(missing_details: list[dict]) -> list[Assumption]:
    return [Assumption(id=d["id"], description=d["description"], source_evidence=d.get("source_evidence"),
                       chosen_interpretation=d["chosen_interpretation"], alternatives=list(d["alternatives"]),
                       risk_level=d["risk_level"], status="registered", experiment_ids=[], observed_impact=None,
                       uncertainty="not yet investigated") for d in missing_details]


def _usable(e: dict) -> bool:
    m = e.get("metrics") or {}
    x = m.get("overall_mean")
    return (isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
            and m.get("nonfinite_runs") == 0 and (m.get("n_runs") or 0) > 0)


def priority(a: Assumption) -> int:
    return _RISK_ORDER.get(a.risk_level, 3)


def apply_experiments(assumptions: list[Assumption], experiments: list[dict], budget_exhausted: bool) -> list[Assumption]:
    """Attach completed experiment evidence to each assumption (deterministic text from analysis results)."""
    out = []
    for a in assumptions:
        exps = [e for e in experiments if (e.get("configuration") or {}).get("assumption_id") == a.id]
        a = a.model_copy(deep=True)
        a.experiment_ids = [e["id"] for e in exps]
        completed = [e for e in exps if e["status"] == "completed"]
        # a completed run counts as investigation only when it produced finite, fully valid measurements
        done = [e for e in completed if _usable(e)]
        if done:
            impacts = []
            for e in done:
                m = e.get("metrics") or {}
                impacts.append(f"{e['id']}: sensitivity {m.get('sensitivity', 'n/a')} for {m.get('primary_metric')} "
                               f"(relative spread {m.get('relative_spread', float('nan')):.1%})"
                               if "relative_spread" in m else f"{e['id']}: {e.get('conclusion')}")
            a.status = "investigated"
            a.observed_impact = "; ".join(impacts)
            material = any((e.get("metrics") or {}).get("sensitivity") == "material" for e in done)
            measured = any("sensitivity" in (e.get("metrics") or {}) for e in done)
            a.uncertainty = ("Material: the unspecified value changes results beyond seed noise; conclusions depend on this choice."
                             if material else
                             "Low within the tested range only; values outside the tested alternatives were not examined."
                             if measured else "Only one value was measured; sensitivity to this choice is unknown.")
        elif completed:
            a.status = "not_investigated"
            a.uncertainty = "Experiment ran but produced no usable (finite, complete) measurements. Impact unknown."
        elif any(e["status"] == "failed" for e in exps):
            a.status, a.uncertainty = "not_investigated", "experiment failed; see logs. Impact unknown."
        else:
            a.status = "not_investigated"
            a.uncertainty = ("Not investigated: experiment budget/time exhausted before this assumption was reached."
                             if budget_exhausted else "Not investigated: no experiment was designed for this assumption.")
        out.append(a)
    return out
