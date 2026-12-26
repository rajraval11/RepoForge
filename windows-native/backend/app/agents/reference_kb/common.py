"""Shared helpers that turn an algorithm SPEC + the actual PDF text into structured, *grounded* output.

Nothing here invents evidence: a claim/equation/detail is emitted only if its pattern is found in the
uploaded paper, and its excerpt is taken verbatim from the PDF text.
"""
from __future__ import annotations

import re
from typing import Any

from ...services.equation_parser import parse_equation
from ...services.pdf_parser import (ParsedPaper, find_sentence, math_is_flattened, math_lines, normalize_math,
                                    normalize_ws)


def detect_algorithm(paper: ParsedPaper, specs: dict[str, dict]) -> str | None:
    text = "\n".join(p.text for p in paper.pages).lower()
    best, best_score = None, 0
    for aid, spec in specs.items():
        score = sum(1 for pat in spec["detect"] if re.search(pat, text, re.IGNORECASE))
        if score > best_score:
            best, best_score = aid, score
    return best if best_score >= 2 else None


def _find_line(paper: ParsedPaper, pattern: str, math: str | None = None) -> tuple[int, str, bool] | None:
    """(page, verbatim line, flattened) for the first line matching `pattern`; else the first line whose
    normalize_math() form matches the structural `math` pattern (LaTeX-typeset PDFs, algorithm boxes)."""
    rx = re.compile(pattern)
    mx = re.compile(math) if math else None
    for p in paper.pages:
        for ln in p.text.splitlines():
            # the symbol alone is not enough when a structural pattern exists: 'vhat_t = v_t / (1 - beta2^(t/2))' is a
            # DIFFERENT equation from Adam's (hard benchmark task hard_srh_adam) and must not be grounded as Adam's
            if rx.search(ln) and (mx is None or mx.search(normalize_math(ln))):
                return p.number, normalize_ws(ln), False
    if mx is None:
        return None
    for p in paper.pages:
        for verbatim, norm in math_lines(p.text):
            if mx.search(norm):
                return p.number, verbatim, math_is_flattened(verbatim)
    return None


def build_understanding(paper: ParsedPaper, spec: dict[str, Any]) -> dict[str, Any]:
    warnings: list[str] = list(paper.injection_warnings)
    equations, eq_ids = [], set()
    for e in spec["equations"]:
        hit = _find_line(paper, e["pattern"], e.get("math"))
        if not hit:
            warnings.append(f"equation {e['id']} expected for this algorithm but not found in the paper text")
            continue
        page, line, flattened = hit
        # The text stays verbatim. A SymPy form is derived only when sub/superscripts survived extraction:
        # 'mt-1' from a flattened PDF line would wrongly parse as 'mt - 1'.
        equations.append({"id": e["id"], "text": line, "source_page": page, "description": e["description"],
                          "sympy_repr": None if flattened else parse_equation(line)})
        if flattened:
            warnings.append(f"equation {e['id']} matched on page {page} from PDF-rendered math; sub/superscripts were "
                            "flattened by the PDF, so no symbolic form was derived")
        eq_ids.add(e["id"])
    claims = []
    for c in spec["claims"]:
        hit = find_sentence(paper, c["pattern"])
        if not hit:
            warnings.append(f"claim {c['id']} not found in the paper; it is not extracted and will not be tested as a paper claim")
            continue
        page, sent = hit
        claims.append({"id": c["id"], "statement": c["statement"], "source_page": page, "source_excerpt": sent,
                       "equation_ids": [x for x in c.get("equations", []) if x in eq_ids],
                       "implementation_paths": [], "test_ids": [], "experiment_ids": [],
                       "verdict": "not_tested", "explanation": None})
    details = []
    for d in spec["details"]:
        if d.get("specified_pattern") and re.search(d["specified_pattern"], "\n".join(p.text for p in paper.pages), re.IGNORECASE):
            continue  # paper specifies it; not a missing detail
        ev = find_sentence(paper, d["mention_pattern"]) if d.get("mention_pattern") else None
        details.append({"id": d["id"], "parameter": d["parameter"], "description": d["description"],
                        "source_evidence": (f"p.{ev[0]}: {ev[1]}" if ev else None),
                        "chosen_interpretation": d["chosen"], "alternatives": d["alternatives"], "risk_level": d["risk"]})
    reported = []
    for r in spec.get("reported", []):
        hit = find_sentence(paper, r["pattern"])
        if not hit:
            continue
        page, sent = hit
        m = re.search(r["pattern"], sent, re.IGNORECASE)
        val = None
        try:
            val = float(m.group(r["group"])) if m and r.get("group") else None
        except (ValueError, IndexError):
            val = None
        reported.append({"id": r["id"], "metric": r["metric"], "value": val, "context": r["context"],
                         "source_page": page, "source_excerpt": sent})
    datasets = [d for d, pat in spec.get("dataset_patterns", {}).items()
                if re.search(pat, "\n".join(p.text for p in paper.pages), re.IGNORECASE)]
    return {"algorithm_id": spec["id"], "title": paper.title or spec["title"], "scope": "component_level",
            "equations": equations, "claims": claims, "components": spec["components"], "missing_details": details,
            "datasets": datasets, "metrics": spec.get("metrics", []), "reported_results": reported,
            "warnings": warnings, "requirements": spec["requirements"]}
