"""Read text, layout, annotations and page images out of a PDF.

Text and annotations come from pdfplumber. Page images come from pypdfium2.
Both libraries have permissive licences.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

import pdfplumber

# A page with fewer characters than this is treated as a scan.
SCAN_CHAR_LIMIT = 40
# Words whose tops differ by less than this (in points) are on one line.
LINE_TOLERANCE = 3.0
# Annotation kinds a person uses to mark an answer. Links and form fields are ignored.
MARK_SUBTYPES = {
    "highlight",
    "circle",
    "square",
    "ink",
    "underline",
    "squiggly",
    "strikeout",
    "stamp",
    "freetext",
    "text",
    "line",
    "polygon",
    "polyline",
}


class PdfError(ValueError):
    """The file is not a PDF that can be read."""


@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float


@dataclass(frozen=True)
class Line:
    page: int  # 1-based
    column: int  # 0 for a single column or the left column, 1 for the right
    words: tuple[Word, ...]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def top(self) -> float:
        return min(w.top for w in self.words)

    @property
    def bottom(self) -> float:
        return max(w.bottom for w in self.words)

    @property
    def x0(self) -> float:
        return self.words[0].x0


@dataclass(frozen=True)
class PageInfo:
    number: int  # 1-based
    width: float
    height: float
    char_count: int

    @property
    def is_scan(self) -> bool:
        return self.char_count < SCAN_CHAR_LIMIT


@dataclass(frozen=True)
class Annotation:
    page: int  # 1-based
    subtype: str
    x0: float
    x1: float
    top: float
    bottom: float


@dataclass
class PdfContent:
    pages: list[PageInfo] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)
    annotations: list[Annotation] = field(default_factory=list)

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def scan_pages(self) -> list[int]:
        return [p.number for p in self.pages if p.is_scan]

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    def page_text(self, number: int) -> str:
        return "\n".join(line.text for line in self.lines if line.page == number)


def looks_like_pdf(data: bytes) -> bool:
    return data[:1024].lstrip().startswith(b"%PDF-")


def count_pages(data: bytes) -> int:
    if not looks_like_pdf(data):
        raise PdfError("The file is not a PDF")
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            return len(pdf.pages)
    except Exception as exc:
        raise PdfError(f"The PDF could not be opened: {exc}") from exc


def _find_column_split(words: list[dict], width: float) -> float | None:
    """Return the x position of the gutter if the page has two text columns."""
    if len(words) < 40:
        return None
    best_start, best_width = 0.0, 0.0
    run_start: float | None = None
    x = width * 0.35
    end = width * 0.65
    step = 2.0
    while x <= end:
        crossing = any(w["x0"] < x < w["x1"] for w in words)
        if not crossing:
            if run_start is None:
                run_start = x
        elif run_start is not None:
            if x - run_start > best_width:
                best_start, best_width = run_start, x - run_start
            run_start = None
        x += step
    if run_start is not None and end - run_start > best_width:
        best_start, best_width = run_start, end - run_start
    if best_width < 8.0:
        return None
    split = best_start + best_width / 2
    left = sum(1 for w in words if w["x1"] <= split)
    right = len(words) - left
    if min(left, right) < 0.2 * len(words):
        return None
    return split


def _build_lines(page_number: int, column: int, words: list[dict]) -> list[Line]:
    lines: list[Line] = []
    current: list[dict] = []
    current_top = 0.0
    for word in sorted(words, key=lambda w: (round(w["top"], 1), w["x0"])):
        if current and abs(word["top"] - current_top) > LINE_TOLERANCE:
            lines.append(_make_line(page_number, column, current))
            current = []
        if not current:
            current_top = word["top"]
        current.append(word)
    if current:
        lines.append(_make_line(page_number, column, current))
    return lines


def _make_line(page_number: int, column: int, words: list[dict]) -> Line:
    ordered = sorted(words, key=lambda w: w["x0"])
    return Line(
        page=page_number,
        column=column,
        words=tuple(
            Word(text=w["text"], x0=w["x0"], x1=w["x1"], top=w["top"], bottom=w["bottom"])
            for w in ordered
        ),
    )


def read_pdf(data: bytes, max_pages: int | None = None) -> PdfContent:
    """Read every page's lines (in reading order) and its annotations."""
    if not looks_like_pdf(data):
        raise PdfError("The file is not a PDF")
    content = PdfContent()
    try:
        pdf = pdfplumber.open(io.BytesIO(data))
    except Exception as exc:
        raise PdfError(f"The PDF could not be opened: {exc}") from exc
    with pdf:
        for index, page in enumerate(pdf.pages):
            if max_pages is not None and index >= max_pages:
                break
            number = index + 1
            words = page.extract_words(keep_blank_chars=False, use_text_flow=False)
            char_count = sum(len(w["text"]) for w in words)
            content.pages.append(
                PageInfo(
                    number=number,
                    width=float(page.width),
                    height=float(page.height),
                    char_count=char_count,
                )
            )
            split = _find_column_split(words, float(page.width))
            if split is None:
                content.lines.extend(_build_lines(number, 0, words))
            else:
                left = [w for w in words if (w["x0"] + w["x1"]) / 2 <= split]
                right = [w for w in words if (w["x0"] + w["x1"]) / 2 > split]
                content.lines.extend(_build_lines(number, 0, left))
                content.lines.extend(_build_lines(number, 1, right))
            for annot in page.annots or []:
                subtype = str((annot.get("data") or {}).get("Subtype", "")).strip("/'").lower()
                if subtype not in MARK_SUBTYPES:
                    continue
                content.annotations.append(
                    Annotation(
                        page=number,
                        subtype=subtype,
                        x0=float(annot["x0"]),
                        x1=float(annot["x1"]),
                        top=float(annot["top"]),
                        bottom=float(annot["bottom"]),
                    )
                )
    return content


def render_page_png(data: bytes, page_number: int, scale: float = 2.0) -> bytes:
    """Render one page (1-based) to PNG bytes. Scale 2.0 is about 144 dpi."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    try:
        page = pdf[page_number - 1]
        image = page.render(scale=scale).to_pil()
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()
    finally:
        pdf.close()
