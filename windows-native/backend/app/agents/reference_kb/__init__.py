"""Offline reference provider: deterministic, scripted answers for a fixed set of known algorithms.

This is NOT an LLM. It exists so the whole pipeline (parsing, grounding, sandboxing, testing,
diagnosis, experiments, reporting) can be developed, tested and benchmarked without an API key.
Results obtained with it say nothing about LLM capability, and every run records the provider.
"""
from __future__ import annotations

from typing import Any

from . import adam, attention, focal_loss
from .common import build_understanding, detect_algorithm

SPECS: dict[str, dict] = {"adam": adam.SPEC, "focal_loss": focal_loss.SPEC, "attention": attention.SPEC}
_EXPERIMENT_DESIGNERS = {"adam": adam.design_experiments, "focal_loss": focal_loss.design_experiments,
                         "attention": attention.design_experiments}


class UnsupportedPaper(Exception):
    pass


def _spec(ctx) -> dict:
    aid = ctx.get("algorithm_id")
    if aid not in SPECS:
        raise UnsupportedPaper(f"offline reference provider has no knowledge for algorithm {aid!r}; configure GEMINI_API_KEY")
    return SPECS[aid]


def _understand(ctx):
    paper = ctx["paper"]
    aid = detect_algorithm(paper, SPECS)
    if aid is None:
        return {"algorithm_id": None, "title": paper.title, "scope": "component_level", "equations": [], "claims": [],
                "components": [], "missing_details": [], "datasets": [], "metrics": [], "reported_results": [],
                "warnings": list(paper.injection_warnings) + [
                    "offline reference provider could not recognise this paper (supported: " + ", ".join(SPECS) + "); "
                    "configure GEMINI_API_KEY for general extraction"],
                "requirements": []}
    u = build_understanding(paper, SPECS[aid])
    missing = [e["id"] for e in SPECS[aid]["equations"] if e["id"] not in {x["id"] for x in u["equations"]}]
    if missing:
        # The paper resembles a known algorithm but its equations differ (e.g. a variant). The scripted provider only
        # knows the textbook form, so running it would test the WRONG mathematics and could report it as supported.
        return {"algorithm_id": None, "title": paper.title, "scope": "component_level", "equations": [], "claims": [],
                "components": [], "missing_details": [], "datasets": [], "metrics": [], "reported_results": [],
                "warnings": list(paper.injection_warnings) + [
                    f"offline reference provider: this paper resembles {aid!r} but its equations {missing} were not found "
                    "in the form the scripted knowledge base implements, so no scripted implementation is run; "
                    "configure GEMINI_API_KEY for this paper"],
                "requirements": []}
    return u


def _plan(ctx):
    s = _spec(ctx)
    comps = ctx["understanding"]["components"]
    return {"summary": f"Implement {s['title']} as NumPy module(s) with the interface given in the requirements.",
            "steps": ["Implement equations as pure NumPy functions", "Validate inputs per interface contract",
                      "Keep experiments in a separate directory"],
            "files": [c["file"] for c in comps],
            "assumption_choices": [{"assumption_id": d["id"], "choice": d["chosen_interpretation"]}
                                   for d in ctx["understanding"]["missing_details"]]}


def _generate_code(ctx):
    s = _spec(ctx)
    src = s["sources_faulty"] if ctx.get("fault_injection") else s["sources_correct"]
    note = f"fault injection enabled (testing only): {s['fault_description']}" if ctx.get("fault_injection") else ""
    return {"files": [{"path": p, "content": c, "rationale": "reference draft"} for p, c in src.items()], "notes": note}


def _repair_code(ctx):
    s = _spec(ctx)
    failing = ", ".join(ctx.get("failing_tests", [])[:5]) or "unknown"
    return {"root_cause": f"Scripted reference repair for failing tests ({failing}): restored the implementation consistent with the paper equations.",
            "files": [{"path": p, "content": c, "rationale": "reference revision"} for p, c in s["sources_correct"].items()],
            "notes": "offline reference provider: repair is scripted, not LLM reasoning"}


def _generate_tests(ctx):
    s = _spec(ctx)
    extracted = {c["id"] for c in ctx["understanding"]["claims"]}
    files = [{"path": p, "content": c, "rationale": "independent test derived from paper equations"} for p, c in s["tests"].items()]
    specs = []
    for name, cat, claims, expected in s["test_specs"]:
        file = next(p for p, c in s["tests"].items() if f"def {name}(" in c)
        specs.append({"id": f"test-{name}", "name": name, "file": file, "category": cat,
                      "claim_ids": [c for c in claims if c in extracted], "expected": expected})
    return {"files": files, "specs": specs}


def _design_experiments(ctx):
    s = _spec(ctx)
    reported = {r["id"]: r["value"] for r in ctx["understanding"]["reported_results"]}
    specs = _EXPERIMENT_DESIGNERS[s["id"]](reported)
    extracted = {c["id"] for c in ctx["understanding"]["claims"]}
    for sp in specs:
        sp["claim_ids"] = [c for c in sp["claim_ids"] if c in extracted]
    path, code = s["experiment_script"]
    from ...schemas.agent_io import ExperimentDesign
    specs = [ExperimentDesign.from_spec(sp).model_dump() for sp in specs]
    return {"specs": specs, "scripts": [{"path": path, "content": code, "rationale": "pre-registered experiment harness"}]}


def _explain_verdicts(ctx):
    items = []
    for c in ctx["claims"]:
        ev = c.get("evidence_summary", "no evidence")
        items.append({"claim_id": c["id"], "explanation": f"Verdict '{c['verdict']}' follows deterministically from executed evidence: {ev}."})
    return {"items": items, "weak_test_notes": ctx.get("weak_test_notes", [])}


_TASKS = {"review_test": lambda ctx: {"test_valid": True, "reason": "offline provider keeps tests unchanged", "files": []}, "repair_experiment": lambda ctx: {"files": [], "notes": "offline provider cannot repair experiments"}, "fix_tests": lambda ctx: {"files": [], "notes": "offline provider cannot amend tests"}, "understand": _understand, "plan": _plan, "generate_code": _generate_code, "repair_code": _repair_code,
          "generate_tests": _generate_tests, "design_experiments": _design_experiments,
          "explain_verdicts": _explain_verdicts}


def dispatch(task: str, ctx: dict[str, Any]) -> dict[str, Any]:
    if task not in _TASKS:
        raise KeyError(f"unknown task {task}")
    return _TASKS[task](ctx)
