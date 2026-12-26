"""Read-only: run the offline reference extraction on a PDF and write equations, claims and warnings as UTF-8.
    py -3.13 -I -S -B verification\\run_script.py <abs path to this file> <pdf> <out.txt>
"""
import json
import sys
from pathlib import Path

from app.agents.reference_kb import SPECS
from app.agents.reference_kb.common import build_understanding, detect_algorithm
from app.services.equation_parser import candidate_equations
from app.services.pdf_parser import parse_pdf

paper = parse_pdf(Path(sys.argv[1]).read_bytes())
aid = detect_algorithm(paper, SPECS)
u = build_understanding(paper, SPECS[aid]) if aid else {}
out = {"pages": paper.page_count, "algorithm": aid,
       "equations": [{k: e[k] for k in ("id", "source_page", "text", "sympy_repr")} for e in u.get("equations", [])],
       "claims": [{"id": c["id"], "page": c["source_page"], "excerpt": c["source_excerpt"][:160]} for c in u.get("claims", [])],
       "warnings": u.get("warnings", []),
       "candidate_equation_lines": len(candidate_equations(paper))}
Path(sys.argv[2]).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
print(f"algorithm={aid} equations={len(out['equations'])} claims={len(out['claims'])} warnings={len(out['warnings'])}")
