import sys
from pathlib import Path

from app.agents.understanding import UnderstandingAgent
from app.config import get_settings
from app.services.llm_client import make_llm
from app.services.pdf_parser import parse_pdf

llm = make_llm(get_settings())
for name in sys.argv[1:] or ["adam", "focal_loss", "attention", "layernorm_heldout"]:
    data = (Path("benchmarks/papers") / f"{name}.pdf").read_bytes()
    paper = parse_pdf(data)
    u = UnderstandingAgent(llm).run(paper, data)
    print(f"== {name}: algo={u.algorithm_id} claims={len(u.claims)} eq={len(u.equations)} details={len(u.missing_details)} "
          f"reported={[(r.metric, r.value) for r in u.reported_results]} datasets={u.datasets}")
    for c in u.claims:
        print("  claim", c.id, "p", c.source_page, "|", c.source_excerpt[:90])
    for e in u.equations:
        print("  eq", e.id, "p", e.source_page, "|", e.text, "| sympy:", (e.sympy_repr or "None")[:50])
    for d in u.missing_details:
        print("  missing", d.id, d.risk_level, "|", (d.source_evidence or "no-quote")[:70])
    for w in u.warnings:
        print("  WARN", w)
