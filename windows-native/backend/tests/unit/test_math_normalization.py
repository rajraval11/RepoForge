"""PDF math normalization (25 Dec): the offline extractor found 0 of 5 Adam equations in the real arXiv paper because
LaTeX-typeset PDFs extract as 'mt ←β1 · mt−1 + (1 −β1) · gt'. Strings below are copied from that PDF's text layer."""
from pathlib import Path

import pytest

from app.agents.reference_kb import SPECS
from app.agents.reference_kb.common import build_understanding
from app.services.equation_parser import candidate_equations
from app.services.pdf_parser import excerpt_is_grounded, math_is_flattened, math_lines, normalize_math, parse_pdf

PAPERS = Path(__file__).resolve().parents[2] / "benchmarks" / "papers"
ADAM = {e["id"]: e for e in SPECS["adam"]["equations"]}


@pytest.mark.parametrize("raw,expected", [
    ("mt ←β1 · mt−1 + (1 −β1) · gt", "mt = beta1 * mt-1 + (1 - beta1) * gt"),
    ("θt ←θt−1 −α · bmt/(√bvt + ϵ)", "thetat = thetat-1 - alpha * bmt/(sqrt bvt + epsilon)"),
    ("|∆t| ≤α · (1 −β1)/√1 −β2", "|Deltat| <= alpha * (1 - beta1)/sqrt 1 - beta2"),
    ("Update biased ﬁrst moment estimate", "Update biased first moment estimate"),   # ligature
    ("m_t = beta1 * m_{t-1}", "m_t = beta1 * m_{t-1}"),                          # ASCII input is left alone
])
def test_normalize_math_maps_pdf_symbols_to_ascii(raw, expected):
    assert normalize_math(raw) == expected


def test_wrapped_expression_is_joined_and_verbatim_text_is_kept():
    text = "bmt ←mt/(1 −βt\n1) (Compute bias-corrected ﬁrst moment estimate)\nbvt ←vt/(1 −βt\n2)"
    rows = math_lines(text)
    assert [r[0] for r in rows] == ["bmt ←mt/(1 −βt 1) (Compute bias-corrected ﬁrst moment estimate)", "bvt ←vt/(1 −βt 2)"]
    assert rows[0][1].startswith("bmt = mt/(1 - betat 1)")
    assert math_is_flattened(rows[0][0]) and not math_is_flattened("m_t = beta1 * m_{t-1}")


@pytest.mark.parametrize("eq,line,should_match", [
    ("eq-adam-m", "mt ←β1 · mt−1 + (1 −β1) · gt (Update biased ﬁrst moment estimate)", True),
    ("eq-adam-v", "vt ←β2 · vt−1 + (1 −β2) · g2", True),
    ("eq-adam-v", "vt = (1 −β2)", False),                     # p.3 prose fragment: same symbol, wrong structure
    ("eq-adam-mhat", "bmt ←mt/(1 −βt 1)", True),
    ("eq-adam-mhat", "mt ←β1 · mt−1 + (1 −β1) · gt", False),  # the first moment is not its bias correction
    ("eq-adam-update", "θt ←θt−1 −α · bmt/(√bvt + ϵ) (Update parameters)", True),
    ("eq-adam-update", "1) and θt ←θt−1 −αt · mt/(√vt + ˆϵ).", False),   # efficiency variant mid-sentence
])
def test_structural_patterns_need_the_right_hand_side(eq, line, should_match):
    import re
    assert bool(re.search(ADAM[eq]["math"], normalize_math(line))) is should_match


def test_real_arxiv_adam_paper_yields_all_five_equations_verbatim_without_invented_sympy():
    paper = parse_pdf((PAPERS / "real" / "adam_arxiv_1412.6980.pdf").read_bytes())
    u = build_understanding(paper, SPECS["adam"])
    eqs = {e["id"]: e for e in u["equations"]}
    assert set(eqs) == set(ADAM)
    for e in eqs.values():
        assert e["source_page"] == 2 and "←" in e["text"]             # the algorithm box, verbatim from the PDF
        assert e["sympy_repr"] is None                                # flattened subscripts: no formula is derived
        assert e["text"].split(" (")[0] in " ".join(paper.page(2).text.split())  # grounded on its page
    claims = {c["id"] for c in u["claims"]}
    assert {"claim-adam-moments", "claim-adam-bias-correction", "claim-adam-scale-invariance",
            "claim-adam-bounded-step"} <= claims
    # these two sentences exist only in the synthetic summary; they must stay dropped, never forced
    assert not claims & {"claim-adam-convergence", "claim-adam-first-step"}
    assert all(excerpt_is_grounded(paper, c["source_page"], c["source_excerpt"]) for c in u["claims"])
    assert sum("flattened by the PDF" in w for w in u["warnings"]) == 5


def test_synthetic_paper_is_unchanged():
    u = build_understanding(parse_pdf((PAPERS / "adam.pdf").read_bytes()), SPECS["adam"])
    assert len(u["equations"]) == 5 and len(u["claims"]) == 6 and not u["warnings"]
    assert all(e["sympy_repr"] for e in u["equations"])               # ASCII equations still get a symbolic form


def test_gemini_equation_hints_include_algorithm_box_assignments():
    paper = parse_pdf((PAPERS / "real" / "adam_arxiv_1412.6980.pdf").read_bytes())
    hints = [t for _, t in candidate_equations(paper)]
    assert any(t.startswith("mt ←β1") for t in hints) and any(t.startswith("θt ←θt−1") for t in hints)
