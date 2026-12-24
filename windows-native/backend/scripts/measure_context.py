"""Measure real prompt-token cost of the understanding step: legacy (whole paper) vs optimized (selected context).

    python scripts/measure_context.py <pdf> [more pdfs]
Uses Gemini count_tokens (exact, no generation). Writes benchmarks/results/context_measurement.json
"""
import json
import sys
from pathlib import Path

from google import genai

from app.agents import UNTRUSTED_NOTE, load_prompt
from app.agents.understanding import _paper_prompt
from app.config import get_settings
from app.services.equation_parser import candidate_equations
from app.services.pdf_parser import parse_pdf

s = get_settings()
client = genai.Client(api_key=s.gemini_api_key)


def legacy_prompt(paper, objective=None, cap=60_000):
    """The pre-optimization builder: every page, all tables, plus equation hints, capped at 60k characters."""
    body = []
    for p in paper.pages:
        body.append(f"=== PAGE {p.number} ===\n{p.text}")
        for i, t in enumerate(p.tables, 1):
            body.append(f"[table {i} on page {p.number}]\n{t}")
    text = "\n".join(body)[:cap]
    hints = "\n".join(f"p.{pg}: {t}" for pg, t in candidate_equations(paper)[:60])
    return (f"{UNTRUSTED_NOTE}\nUser objective (trusted): {objective or 'reproduce the main algorithmic component'}\n"
            f"Equation-like lines detected heuristically:\n{hints}\n<untrusted_paper>\n{text}\n</untrusted_paper>")


def count(prompt: str) -> int:
    system = load_prompt("understanding")
    r = client.models.count_tokens(model=s.gemini_model, contents=system + "\n\n" + prompt)
    return r.total_tokens


rows = []
for f in sys.argv[1:]:
    paper = parse_pdf(Path(f).read_bytes())
    before = legacy_prompt(paper)
    after, ctx = _paper_prompt(paper, None, s.paper_context_chars)
    row = {"paper": Path(f).name, "pages": paper.page_count, "chars_full": ctx.chars_full, "chars_before": len(before),
           "chars_after": len(after), "tokens_before": count(before), "tokens_after": count(after),
           "pages_kept": ctx.pages_kept, "references_dropped_from_page": ctx.references_dropped_from_page}
    row["reduction"] = round(1 - row["tokens_after"] / row["tokens_before"], 3)
    rows.append(row)
    print(json.dumps(row))
Path("benchmarks/results").mkdir(exist_ok=True)
Path("benchmarks/results/context_measurement.json").write_text(json.dumps({"model": s.gemini_model, "rows": rows}, indent=2))
