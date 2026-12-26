"""Read text, layout, annotations and page images out of a PDF.

Text and annotations come from pdfplumber. Page images come from pypdfium2.
Both libraries have permissive licences.
"""

from __future__ import annotations

import io
import re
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


# Headers and footers often run across both columns, so they are left out
# when looking for the gap between columns.
HEADER_ZONE, FOOTER_ZONE = 0.06, 0.10


def _body_words(words: list[dict], height: float) -> list[dict]:
    low, high = height * HEADER_ZONE, height * (1 - FOOTER_ZONE)
    return [w for w in words if w["top"] >= low and w["bottom"] <= high]


def _crossing(words: list[dict], x: float) -> int:
    return sum(1 for w in words if w["x0"] < x < w["x1"])


def _find_column_split(words: list[dict], width: float, height: float) -> float | None:
    """Return the x position of the gap if the page has two text columns.

    The gap can be only a few points wide, so this looks for the position near
    the middle of the page that the fewest words cross, not for a wide empty band.
    In single-column text nearly every line has a word across any such position.
    """
    body = _body_words(words, height)
    if len(body) < 40:
        return None
    allowed = max(1, len(body) // 100)
    best: tuple[int, float, float] | None = None  # (crossing, run start, run end)
    run_start: float | None = None
    run_count = 0
    x = width * 0.35
    end = width * 0.65
    while x <= end + 0.5:
        count = _crossing(body, x) if x <= end else allowed + 1
        if count <= allowed:
            if run_start is None:
                run_start, run_count = x, count
            run_count = min(run_count, count)
        elif run_start is not None:
            candidate = (run_count, run_start, x - 0.5)
            if (
                best is None
                or candidate[0] < best[0]
                or (candidate[0] == best[0] and candidate[2] - candidate[1] > best[2] - best[1])
            ):
                best = candidate
            run_start = None
        x += 0.5
    if best is None:
        return None
    split = (best[1] + best[2]) / 2
    left = sum(1 for w in body if (w["x0"] + w["x1"]) / 2 <= split)
    right = len(body) - left
    if min(left, right) < 0.2 * len(body):
        return None
    return split


def _fits_split(words: list[dict], height: float, split: float) -> bool:
    """Whether a split found on other pages also suits this page."""
    body = _body_words(words, height)
    if len(body) < 10:
        return True
    return _crossing(body, split) <= max(2, len(body) // 20)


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


def _furniture_key(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\d+", "", text)).strip().lower()


def _in_margin(word: dict, height: float) -> bool:
    return word["bottom"] <= height * HEADER_ZONE or word["top"] >= height * (1 - FOOTER_ZONE)


def _without_page_furniture(raw_pages: list[tuple]) -> list[tuple]:
    """Remove running headers, footers and page numbers from every page's words.

    A line counts as furniture when the same text, ignoring digits, sits in the
    header or footer zone of many pages. A line of digits alone there is a page
    number. This runs on whole-width lines, before the page is split into columns,
    because a footer usually runs across both columns.
    """
    margin_lines = {
        number: _build_lines(number, 0, [w for w in words if _in_margin(w, height)])
        for number, _, height, words, _ in raw_pages
    }
    seen: dict[str, set[int]] = {}
    for number, lines in margin_lines.items():
        for line in lines:
            seen.setdefault(_furniture_key(line.text), set()).add(number)
    threshold = max(3, int(len(raw_pages) * 0.4))
    repeated = {key for key, on_pages in seen.items() if key and len(on_pages) >= threshold}

    cleaned = []
    for number, width, height, words, annots in raw_pages:
        drop = set()
        for line in margin_lines[number]:
            key = _furniture_key(line.text)
            if key in repeated or (key == "" and len(raw_pages) >= 3):
                drop.update((w.x0, w.top, w.text) for w in line.words)
        kept = [w for w in words if (w["x0"], w["top"], w["text"]) not in drop]
        cleaned.append((number, width, height, kept, annots))
    return cleaned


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
        raw_pages = []
        for index, page in enumerate(pdf.pages):
            if max_pages is not None and index >= max_pages:
                break
            words = page.extract_words(keep_blank_chars=False, use_text_flow=False)
            width, height = float(page.width), float(page.height)
            annots = []
            for annot in page.annots or []:
                subtype = str((annot.get("data") or {}).get("Subtype", "")).strip("/'").lower()
                if subtype not in MARK_SUBTYPES:
                    continue
                annots.append(
                    Annotation(
                        page=index + 1,
                        subtype=subtype,
                        x0=float(annot["x0"]),
                        x1=float(annot["x1"]),
                        top=float(annot["top"]),
                        bottom=float(annot["bottom"]),
                    )
                )
            raw_pages.append((index + 1, width, height, words, annots))
            # pdfplumber keeps every object of every page it has read. On a paper
            # with drawn-in pen marks that grew to over 500 MB for 60 pages.
            page.close()

    raw_pages = _without_page_furniture(raw_pages)
    splits = {
        number: _find_column_split(words, width, height)
        for number, width, height, words, _ in raw_pages
    }
    found = sorted(value for value in splits.values() if value is not None)
    text_pages = sum(1 for _, _, _, words, _ in raw_pages if len(words) >= 40)
    # When most pages are two-column, a page where the gap was missed uses the usual one.
    usual = found[len(found) // 2] if text_pages and len(found) >= 0.6 * text_pages else None

    for number, width, height, words, annots in raw_pages:
        content.pages.append(
            PageInfo(
                number=number,
                width=width,
                height=height,
                char_count=sum(len(w["text"]) for w in words),
            )
        )
        split = splits[number]
        if split is None and usual is not None and _fits_split(words, height, usual):
            split = usual
        if split is None:
            content.lines.extend(_build_lines(number, 0, words))
        else:
            left = [w for w in words if (w["x0"] + w["x1"]) / 2 <= split]
            right = [w for w in words if (w["x0"] + w["x1"]) / 2 > split]
            content.lines.extend(_build_lines(number, 0, left))
            content.lines.extend(_build_lines(number, 1, right))
        content.annotations.extend(annots)
    return content


class PageRenderer:
    """Renders pages of one PDF as images, keeping the file open between pages.

    Use as a context manager. Each image is the caller's to drop: nothing is cached.
    """

    def __init__(self, data: bytes) -> None:
        import pypdfium2 as pdfium

        self._pdf = pdfium.PdfDocument(data)

    def image(self, page_number: int, scale: float = 2.0):  # noqa: ANN201 (PIL image)
        """One page (1-based) as an RGB image. Scale 2.0 is about 144 dpi."""
        page = self._pdf[page_number - 1]
        try:
            bitmap = page.render(scale=scale)
            try:
                return bitmap.to_pil().convert("RGB")
            finally:
                bitmap.close()
        finally:
            page.close()

    def __enter__(self) -> PageRenderer:
        return self

    def __exit__(self, *_: object) -> None:
        self._pdf.close()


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
