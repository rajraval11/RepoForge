"""Compact, per-agent views of the structured requirements.

Each agent receives only the fields it needs. Verification and experiment design also
receive a bounded, separately delimited selection of the paper's experimental protocol.
"""
from __future__ import annotations

import json


def compact(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def _eqs(u):
    return [{"id": e["id"], "text": e["text"]} for e in u.get("equations", [])]


def _comps(u):
    return [{"id": c["id"], "file": c["file"], "signature": c["signature"], "equation_ids": c.get("equation_ids", [])}
            for c in u.get("components", [])]


def _choices(u):
    return [{"id": d["id"], "parameter": d["parameter"], "chosen": d["chosen_interpretation"]} for d in u.get("missing_details", [])]


def view_for_tests(u: dict) -> str:
    """Tests are derived from claims, equations and the interface contract only (never from code)."""
    return compact({"claims": [{"id": c["id"], "statement": c["statement"], "equation_ids": c.get("equation_ids", []),
                                "page": c.get("source_page")} for c in u["claims"]],
                    "equations": _eqs(u), "components": _comps(u), "requirements": u.get("requirements", []),
                    "assumption_choices": _choices(u), "datasets": u.get("datasets", []),
                    "metrics": u.get("metrics", [])})


def view_for_code(u: dict) -> str:
    return compact({"equations": _eqs(u), "components": _comps(u), "requirements": u.get("requirements", []),
                    "assumption_choices": _choices(u)})


def view_for_experiments(u: dict, assumptions: list[dict], has_dataset: bool) -> str:
    return compact({
        "claims": [{"id": c["id"], "statement": c["statement"]} for c in u["claims"]],
        "assumptions": [{"id": a["id"], "parameter": a.get("description", "")[:100], "chosen": a["chosen_interpretation"],
                         "alternatives": a["alternatives"], "risk": a["risk_level"]} for a in assumptions],
        "reported_results": [{"id": r["id"], "metric": r["metric"], "value": r["value"], "context": r["context"]}
                             for r in u.get("reported_results", [])],
        "components": [{"file": c["file"], "signature": c["signature"]} for c in u.get("components", [])],
        "datasets_in_paper": u.get("datasets", []), "user_dataset_available": has_dataset})
