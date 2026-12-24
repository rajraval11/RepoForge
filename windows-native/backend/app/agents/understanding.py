"""Agent 1: Research Understanding. Produces a validated, source-grounded PaperUnderstanding."""
from __future__ import annotations

import json

from ..schemas.claim import PaperUnderstanding, Verdict
from ..security.path_validation import UnsafePathError, normalize_relative_path
from ..config import get_settings
from ..services.context_selector import SelectedContext, select_paper_context
from ..services.equation_parser import parse_equation
from ..services.llm_client import LLMClient
from ..services.pdf_parser import ParsedPaper, excerpt_is_grounded, render_page_png
from . import UNTRUSTED_NOTE, load_prompt



def _paper_prompt(paper: ParsedPaper, objective: str | None, budget_chars: int) -> tuple[str, SelectedContext]:
    """Send only the deterministically selected, relevant parts of the paper (never the whole PDF text)."""
    ctx = select_paper_context(paper, budget_chars)
    return (f"{UNTRUSTED_NOTE}\nUser objective (trusted): {objective or 'reproduce the main algorithmic component'}\n"
            f"The excerpt below was pre-selected from a {paper.page_count}-page paper (equations, algorithms, tables and key "
            f"claim sentences; references removed). Page markers are real page numbers.\n"
            f"<untrusted_paper>\n{ctx.text}\n</untrusted_paper>"), ctx

def validate_and_ground(u: PaperUnderstanding, paper: ParsedPaper) -> PaperUnderstanding:
    """Discard anything not backed by the PDF text; never trust model-provided evidence."""
    warnings = list(u.warnings)
    u.scope = "component_level"
    eqs, seen = [], set()
    for e in u.equations:
        if e.id in seen or not (1 <= e.source_page <= paper.page_count):
            warnings.append(f"equation {e.id} discarded (duplicate id or invalid page)")
            continue
        seen.add(e.id)
        e.sympy_repr = e.sympy_repr or parse_equation(e.text)
        eqs.append(e)
    claims, cseen = [], set()
    for c in u.claims:
        if c.id in cseen:
            continue
        if not excerpt_is_grounded(paper, c.source_page, c.source_excerpt):
            warnings.append(f"claim {c.id} discarded: quotation not found on page {c.source_page}")
            continue
        cseen.add(c.id)
        c.equation_ids = [x for x in c.equation_ids if x in seen]
        c.verdict, c.explanation = Verdict.not_tested, None  # verdicts only come from executed evidence
        c.test_ids, c.experiment_ids, c.implementation_paths = [], [], []
        claims.append(c)
    comps = []
    for comp in u.components:
        try:
            comp.file = normalize_relative_path(comp.file)
        except UnsafePathError:
            warnings.append(f"component {comp.id} discarded: unsafe file path")
            continue
        if not comp.file.startswith("reproduction/") or not comp.file.endswith(".py"):
            warnings.append(f"component {comp.id} discarded: file must be reproduction/*.py")
            continue
        comp.equation_ids = [x for x in comp.equation_ids if x in seen]
        comps.append(comp)
    u.equations, u.claims, u.components, u.warnings = eqs, claims, comps, warnings
    return u


class UnderstandingAgent:
    def __init__(self, llm: LLMClient):
        self.llm = llm
        self.last_context: SelectedContext | None = None

    def run(self, paper: ParsedPaper, pdf_bytes: bytes | None = None, objective: str | None = None) -> PaperUnderstanding:
        images = None
        if self.llm.provider == "gemini" and pdf_bytes:
            figs = [p.number for p in paper.pages if len(p.text) < 200][:2]  # only pages with (almost) no extractable text
            images = [render_page_png(pdf_bytes, n) for n in figs] or None
        prompt, self.last_context = _paper_prompt(paper, objective, get_settings().paper_context_chars)
        u = self.llm.structured("understand", PaperUnderstanding, load_prompt("understanding"), prompt,
                                context={"paper": paper}, images=images)
        return validate_and_ground(u, paper)
