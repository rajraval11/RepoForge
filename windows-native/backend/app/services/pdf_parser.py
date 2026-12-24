"""PDF parsing with page-level provenance (PyMuPDF)."""
from __future__ import annotations

import hashlib
import re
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


def is_equation_line(line: str) -> bool:
    """Short, symbol-heavy line containing '=' and not ending a sentence (display equation)."""
    line = line.strip()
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
