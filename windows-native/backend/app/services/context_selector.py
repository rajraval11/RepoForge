"""Deterministic selection of the paper content that the understanding agent actually needs.

No LLM involved. Keeps display equations, algorithm blocks, tables with numbers, the abstract and the highest-scoring
claim/definition/result sentences within a character budget; drops the reference list and everything after it.
Grounding of quotations is still validated against the FULL paper text, so selection can never create false evidence.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .pdf_parser import ParsedPaper, is_equation_line, normalize_ws, split_sentences

_CUES = re.compile(
    r"\b(we (?:propose|show|prove|introduce|present|derive|find|use|set|choose)|theorem|lemma|proposition|corollary|"
    r"bound(?:ed|s)?|converge\w*|equivalent|invarian\w*|reduces? to|special case|algorithm|update\w*|initiali[sz]\w*|"
    r"bias\w*|hyper-?parameters?|default|set to|learning rate|step ?size|seed|epsilon|decay|momentum|"
    r"outperform\w*|achiev\w*|accuracy|error|loss|result\w*|experiment\w*|dataset|batch|normaliz\w*|variance|mean|"
    r"gradient|softmax|probability|assum\w*|propert\w*|guarantee\w*)\b", re.I)
_REF_HEAD = re.compile(r"^\s*(?:\d+\.?\s*|[A-Z]\.?\s*)?(references|bibliography)\s*$", re.I)
_EQ_NUM = re.compile(r".{3,}\(\d{1,2}\)\s*$")
_MATHY = re.compile(r"[=<>^∑∏∇√∈≤≥±]|\\frac|_\{|\bsqrt\b|\blog\b|\bexp\b")


@dataclass
class SelectedContext:
    text: str
    chars_full: int
    chars_selected: int
    pages_kept: list[int]
    references_dropped_from_page: int | None

    @property
    def ratio(self) -> float:
        return self.chars_selected / max(1, self.chars_full)


def _units(paper: ParsedPaper):
    ref_page = None
    for p in paper.pages:
        lines = p.text.splitlines()
        cut = next((i for i, ln in enumerate(lines) if _REF_HEAD.match(ln)), None)
        if ref_page is not None:
            break
        if cut is not None and p.number > 1:  # a heading named References on page 1 is unlikely to be the bibliography
            ref_page, lines = p.number, lines[:cut]
        kept = "\n".join(lines)
        order = 0
        if p.number == 1:
            yield (p.number, order, 8.0, "abstract", normalize_ws(kept[:1100]))
            order += 1
        i = 0
        while i < len(lines):
            ln = lines[i].strip()
            if re.match(r"^(algorithm|procedure)\s*\d*\b", ln, re.I):
                block = " | ".join(x.strip() for x in lines[i:i + 14] if x.strip())
                yield (p.number, order, 10.0, "algorithm", block[:1400])
                i += 14
                order += 1
                continue
            if is_equation_line(ln) or _EQ_NUM.match(ln):
                yield (p.number, order, 10.0, "equation", normalize_ws(ln))
                order += 1
            i += 1
        non_eq = "\n".join(x for x in lines if not is_equation_line(x))
        for s in split_sentences(non_eq):
            if len(s) < 30:
                continue
            score = 2.0 * len(_CUES.findall(s)) + (1.5 if re.search(r"\d", s) and re.search(r"[=%]|\bof about\b", s) else 0) \
                + (1.0 if _MATHY.search(s) else 0)
            yield (p.number, order, score, "sentence", s[:600])
            order += 1
        for t in p.tables:
            if re.search(r"\d", t):
                yield (p.number, order, 6.0, "table", t[:700])
                order += 1


def select_paper_context(paper: ParsedPaper, budget_chars: int = 14000) -> SelectedContext:
    units = list(_units(paper))
    full = sum(len(p.text) for p in paper.pages)
    ref_page = next((p.number for p in paper.pages if p.number > 1 and any(_REF_HEAD.match(x) for x in p.text.splitlines())), None)
    must = [u for u in units if u[3] in ("equation", "algorithm", "abstract")]
    chosen, used = [], 0
    for u in sorted(must, key=lambda u: -u[2]):
        if used + len(u[4]) <= budget_chars * 0.6:  # leave room for claim sentences even in equation-heavy papers
            chosen.append(u)
            used += len(u[4]) + 8
    rest = [u for u in units if u not in chosen and u[2] >= 2.0]
    for u in sorted(rest, key=lambda u: (-u[2], u[0], u[1])):
        if used + len(u[4]) > budget_chars:
            continue
        chosen.append(u)
        used += len(u[4]) + 8
    chosen.sort(key=lambda u: (u[0], u[1]))
    out, last_page = [], None
    for page, _o, _s, kind, text in chosen:
        if page != last_page:
            out.append(f"[page {page}]")
            last_page = page
        out.append(text)
    text = "\n".join(out)
    return SelectedContext(text, full, len(text), sorted({u[0] for u in chosen}), ref_page)
