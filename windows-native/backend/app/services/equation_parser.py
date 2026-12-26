"""Equation detection and *safe* SymPy parsing of untrusted paper text.

We never hand paper text to SymPy's eval-based parser directly. Only a strict arithmetic grammar is
accepted: identifiers become plain Symbols, and function calls are limited to a whitelist.
"""
from __future__ import annotations

import re

import sympy as sp
from sympy.parsing.sympy_parser import parse_expr, standard_transformations

from .pdf_parser import ParsedPaper, math_lines, normalize_ws

ALLOWED_FUNCS = {"sqrt": sp.sqrt, "exp": sp.exp, "log": sp.log, "ln": sp.log, "sin": sp.sin, "cos": sp.cos,
                 "tanh": sp.tanh, "abs": sp.Abs, "softmax": sp.Function("softmax")}
# Only the SymPy constructors that the parser's own transformations emit; no builtins, no `from sympy import *`.
_PARSER_GLOBALS = {"__builtins__": {}, "Integer": sp.Integer, "Float": sp.Float, "Rational": sp.Rational,
                   "Symbol": sp.Symbol, "Function": sp.Function, "Add": sp.Add, "Mul": sp.Mul, "Pow": sp.Pow}
_SAFE_CHARS = re.compile(r"^[A-Za-z0-9_\s+\-*/^().,{}]+$")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_EQ_LINE = re.compile(r"^[^=<>]{1,60}=[^=].{1,160}$")


def _sanitize_side(expr: str) -> str:
    # subscripts: m_{t-1} -> m_tm1, g_{t} -> g_t
    expr = re.sub(r"_\{([^}]*)\}", lambda m: "_" + re.sub(r"[^A-Za-z0-9]", "", m.group(1).replace("-", "m")), expr)
    return expr.replace("{", "").replace("}", "").replace("^", "**")


def safe_sympy(expr: str) -> sp.Expr | None:
    if not expr or len(expr) > 200 or not _SAFE_CHARS.match(expr) or "__" in expr:
        return None
    expr = _sanitize_side(expr.strip())
    local: dict = {}
    for m in _IDENT.finditer(expr):
        name = m.group(0)
        after = expr[m.end():].lstrip()
        if after.startswith("("):
            if name not in ALLOWED_FUNCS:
                # unknown name followed by "(" -> implicit multiplication is not supported; reject
                return None
            local[name] = ALLOWED_FUNCS[name]
        else:
            local.setdefault(name, sp.Symbol(name))
    try:
        return parse_expr(expr, local_dict=local, global_dict=dict(_PARSER_GLOBALS),
                          transformations=standard_transformations, evaluate=False)
    except Exception:
        return None


def parse_equation(text: str) -> str | None:
    """Return sympy repr of 'lhs = rhs' if the text parses under the safe grammar, else None."""
    t = normalize_ws(text)
    if t.count("=") != 1:
        return None
    lhs, rhs = t.split("=")
    a, b = safe_sympy(lhs), safe_sympy(rhs)
    if a is None or b is None:
        return None
    return str(sp.Eq(a, b, evaluate=False))


def candidate_equations(paper: ParsedPaper) -> list[tuple[int, str]]:
    """Heuristic equation-like lines (page, text) used as LLM hints and for grounding checks."""
    out: list[tuple[int, str]] = []
    for p in paper.pages:
        for verbatim, norm in math_lines(p.text):
            # algorithm-box assignments ('mt ←β1 · mt−1 + ...') are only recognisable after normalize_math()
            ln = norm if ("←" in verbatim or "⟵" in verbatim) else verbatim.strip()
            if _EQ_LINE.match(ln) and re.search(r"[A-Za-z]\w*\s*[=]\s*.*[\w)]", ln) and not ln.endswith("."):
                out.append((p.number, verbatim))  # hints stay verbatim; the model sees exactly what the PDF says
    return out
