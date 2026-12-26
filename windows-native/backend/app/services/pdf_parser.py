"""PDF parsing with page-level provenance (PyMuPDF)."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field

import pymupdf

_WS = re.compile(r"\s+")
INJECTION_PATTERNS = [
    r"ignore (all |any )?(the )?(previous|prior|above) (instructions|prompts?)",
    r"disregard (all |any )?(the )?(previous|prior|above)",
    r"you are now\b", r"system prompt", r"new instructions?:",
    r"reveal .{0,30}(api[ _-]?key|secret|password|credential)",
    r"(run|execute) the following (command|code)", r"<\|.{0,20}\|>", r"\bos\.system\b|\bsubprocess\b",
]


def normalize_ws(text: str) -> str:
    return _WS.sub(" ", text).strip()


@dataclass
class PageText:
    number: int  # 1-based
    text: str
    tables: list[str] = field(default_factory=list)
    has_images: bool = False


@dataclass
class ParsedPaper:
    sha256: str
    page_count: int
    title: str | None
    pages: list[PageText]
    injection_warnings: list[str]

    def page(self, n: int) -> PageText:
        return self.pages[n - 1]

    def full_text(self) -> str:
        return "\n\n".join(f"[page {p.number}]\n{p.text}" for p in self.pages)


def _clean_page_text(raw: str) -> str:
    raw = raw.replace("\u00ad", "")
    raw = re.sub(r"-\n(?=[a-z])", "", raw)  # de-hyphenate line wraps
    return raw


def parse_pdf(data: bytes) -> ParsedPaper:
    doc = pymupdf.open(stream=data, filetype="pdf")
    pages: list[PageText] = []
    warnings: list[str] = []
    try:
        meta_title = (doc.metadata or {}).get("title") or None
        for i, page in enumerate(doc, start=1):
            text = _clean_page_text(page.get_text("text"))
            tables: list[str] = []
            try:
                for t in page.find_tables().tables:
                    rows = t.extract()
                    tables.append("\n".join(" | ".join((c or "").strip() for c in r) for r in rows))
            except Exception:
                pass
            pages.append(PageText(i, text, tables, bool(page.get_images())))
            for pat in INJECTION_PATTERNS:
                if re.search(pat, text, re.IGNORECASE):
                    warnings.append(f"page {i}: text resembles an embedded instruction ({pat[:30]}...); treated as untrusted data")
    finally:
        doc.close()
    title = meta_title
    if not title and pages:
        first = [ln.strip() for ln in pages[0].text.splitlines() if ln.strip()]
        title = first[0][:200] if first else None
    return ParsedPaper(hashlib.sha256(data).hexdigest(), len(pages), title, pages, sorted(set(warnings)))


def render_page_png(data: bytes, page_number: int, dpi: int = 110) -> bytes:
    """Render a page to PNG (for multimodal models when text extraction is poor)."""
    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        return doc[page_number - 1].get_pixmap(dpi=dpi).tobytes("png")
    finally:
        doc.close()


_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\[])")
_EQ_LIKE = re.compile(r"^[^=<>]{1,60}=[^=].{1,160}$")

# ---- mathematical text normalization ------------------------------------------------------------------------------
# PDFs typeset with LaTeX extract math as Unicode symbols, and algorithm boxes write assignments with an arrow:
#   'mt ←β1 · mt−1 + (1 −β1) · gt'   (real arXiv Adam paper, p.2)
# normalize_math() maps that to an ASCII form ('mt = beta1 * mt-1 + (1 -beta1) * gt') that patterns and the safe
# SymPy parser can read. It is used ONLY for matching and parsing: stored equation text and claim excerpts stay
# verbatim from the PDF so grounding remains exact. Subscripts flattened by the PDF ('mt', 'β1') are not restored,
# because 'mt-1' could equally be 'm_t - 1'; callers must not derive formulas from such lines (see math_is_flattened).
_GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "ζ": "zeta", "η": "eta", "θ": "theta",
          "ϑ": "theta", "ι": "iota", "κ": "kappa", "λ": "lambda", "μ": "mu", "ν": "nu", "ξ": "xi", "π": "pi", "ρ": "rho",
          "σ": "sigma", "ς": "sigma", "τ": "tau", "υ": "upsilon", "φ": "phi", "ϕ": "phi", "χ": "chi", "ψ": "psi",
          "ω": "omega", "Γ": "Gamma", "Δ": "Delta", "∆": "Delta", "Θ": "Theta", "Λ": "Lambda", "Σ": "Sigma",
          "Φ": "Phi", "Ψ": "Psi", "Ω": "Omega", "∇": "nabla"}
_SYMBOLS = {"←": " = ", "⟵": " = ", ":=": " = ", "≔": " = ", "−": "-", "–": "-", "·": "*", "⋅": "*", "×": "*",
            "∗": "*", "√": "sqrt ", "≤": "<=", "≥": ">=", "≈": "~=", "≠": "!=", "±": "+-", "∈": " in ", "∑": "sum",
            "∏": "prod", "∞": "inf", "ˆ": "", "̂": "", "‖": "|", "⁄": "/"}
_MATH_TRANS = str.maketrans({k: v for k, v in _SYMBOLS.items() if len(k) == 1})
_GREEK_RX = re.compile("[" + "".join(_GREEK) + "]")


def normalize_math(text: str) -> str:
    """ASCII form of a line of PDF math, for matching and safe parsing only (never for display or grounding)."""
    t = unicodedata.normalize("NFKC", text)  # ligatures (ﬁ -> fi), lunate epsilon (ϵ -> ε), compatibility forms
    t = t.replace(":=", " = ").translate(_MATH_TRANS)
    # Greek letters become names. A space separates the name only from a preceding token ('2β' -> '2 beta'), never from
    # punctuation ('(β1' -> '(beta1', '|∆t|' -> '|Deltat|'); the index stays attached ('β1' -> 'beta1').
    # An operator glued to the letter is spaced too ('(1 −β1)' -> '(1 - beta1)', '≤α' -> '<= alpha').
    t = _GREEK_RX.sub(lambda m: (" " if m.start() and re.match(r"[A-Za-z0-9_)+\-*/=<>]", t[m.start() - 1]) else "")
                      + _GREEK[m.group(0)], t)
    return normalize_ws(t)


def math_lines(text: str, max_join: int = 2) -> list[tuple[str, str]]:
    """(verbatim line, normalized line) pairs. A line whose parentheses are left open (an expression wrapped by the PDF
    layout, e.g. 'bmt ←mt/(1 −βt' + '1) (Compute ...)') is joined with up to `max_join` following lines."""
    raw = text.splitlines()
    out, i = [], 0
    while i < len(raw):
        line, j = raw[i], i
        while line.count("(") > line.count(")") and j - i < max_join and j + 1 < len(raw):
            j += 1
            line = line.rstrip() + " " + raw[j].strip()
        out.append((normalize_ws(line), normalize_math(line)))
        i = j + 1
    return out


def math_is_flattened(verbatim: str) -> bool:
    """True when the PDF rendered math symbols (Greek, arrows, U+2212...) so that sub/superscripts were flattened."""
    return any(ch in verbatim for ch in "←−·√∇") or any(ch in verbatim for ch in _GREEK)


def is_equation_line(line: str) -> bool:
    """Short, symbol-heavy line containing '=' (or an algorithm-box arrow) and not ending a sentence (display equation)."""
    line = line.strip()
    if "←" in line or "⟵" in line:
        line = normalize_math(line)
    if not _EQ_LIKE.match(line) or line.endswith(".") or len(line) > 90:
        return False
    return len(re.findall(r"\b[A-Za-z]{4,}\b", line)) <= 4


def split_sentences(text: str) -> list[str]:
    """Sentences of prose; display-equation lines are excluded so they never get glued into a quotation."""
    paragraphs: list[list[str]] = [[]]
    for ln in text.splitlines():
        if not ln.strip():
            paragraphs.append([])
        elif is_equation_line(ln):
            paragraphs.append([])
        else:
            paragraphs[-1].append(ln)
    out: list[str] = []
    for para in paragraphs:
        flat = normalize_ws(" ".join(para))
        out.extend(s.strip() for s in _SENT.split(flat) if len(s.strip()) > 15)
    return out


def find_sentence(paper: ParsedPaper, pattern: str) -> tuple[int, str] | None:
    """First sentence (verbatim from the PDF text, whitespace-normalized) matching regex; returns (page, sentence)."""
    rx = re.compile(pattern, re.IGNORECASE)
    for p in paper.pages:
        for s in split_sentences(p.text):
            if rx.search(s):
                return p.number, s
    return None


def excerpt_is_grounded(paper: ParsedPaper, page: int, excerpt: str) -> bool:
    """True iff the excerpt occurs (whitespace-normalized, case-insensitive) on the claimed page."""
    if not (1 <= page <= paper.page_count) or not excerpt.strip():
        return False
    return normalize_ws(excerpt).lower() in normalize_ws(paper.page(page).text).lower()
