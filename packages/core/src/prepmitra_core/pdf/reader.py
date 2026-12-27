"""Read text, layout, annotations and page images out of a PDF.

Text, annotations and page images come from pypdfium2 (pdfium, C code). pdfplumber
is the fallback for a file pdfium cannot open. Both have permissive licences.
"""

from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass, field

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
    # A second-language column was present but stored as drawings, and left out.
    unread_column: bool = False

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
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(data)
        try:
            return len(pdf)
        finally:
            pdf.close()
    except Exception as exc:
        raise PdfError(f"The PDF could not be opened: {exc}") from exc


# Each column of a two-column page holds at least this share of the page's words.
COLUMN_SHARE = 0.2
# Some bilingual papers store one language as drawings, not text. All that can be
# read of that column is its question numbers, option letters and the odd English
# term: a thin "skeleton" beside the real text. It is recognised by holding at
# least this share of the words, and under SKELETON_LETTERS of the other side's letters.
SKELETON_SHARE = 0.03
SKELETON_LETTERS = 0.25

# Headers and footers often run across both columns, so they are left out
# when looking for the gap between columns.
HEADER_ZONE, FOOTER_ZONE = 0.06, 0.10


def _body_words(words: list[dict], height: float) -> list[dict]:
    low, high = height * HEADER_ZONE, height * (1 - FOOTER_ZONE)
    return [w for w in words if w["top"] >= low and w["bottom"] <= high]


def _crossing(words: list[dict], x: float) -> int:
    return sum(1 for w in words if w["x0"] < x < w["x1"])


def _find_column_split(
    words: list[dict], width: float, height: float, min_share: float = COLUMN_SHARE
) -> float | None:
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
    if min(left, right) < min_share * len(body):
        return None
    return split


@dataclass(frozen=True)
class _Skeleton:
    splits: dict[int, float]  # page number -> x of the gap
    usual: float
    right_side: bool  # the unreadable column is the right one


def _skeleton_column(raw_pages: list[RawPage], text_pages: int) -> _Skeleton | None:
    """Find a column that holds only the bones of a language stored as drawings.

    Looked for only when the paper is not an ordinary two-column one. The gap must
    be in about the same place on most pages, and one side must hold far fewer
    letters than the other over the whole paper.
    """
    if not text_pages:
        return None
    splits = {}
    for number, width, height, words, _ in raw_pages:
        gap = _find_column_split(words, width, height, min_share=SKELETON_SHARE)
        if gap is not None:
            splits[number] = gap
    if len(splits) < 0.6 * text_pages:
        return None
    ordered = sorted(splits.values())
    usual = ordered[len(ordered) // 2]
    page_width = max(width for _, width, _, _, _ in raw_pages)
    splits = {n: gap for n, gap in splits.items() if abs(gap - usual) <= 0.05 * page_width}
    if len(splits) < 0.6 * text_pages:
        return None
    left = right = 0
    for number, _, height, words, _ in raw_pages:
        gap = splits.get(number)
        if gap is None:
            continue
        for word in _body_words(words, height):
            letters = sum(1 for char in word["text"] if char.isalpha())
            if (word["x0"] + word["x1"]) / 2 > gap:
                right += letters
            else:
                left += letters
    if right < SKELETON_LETTERS * left:
        return _Skeleton(splits, usual, right_side=True)
    if left < SKELETON_LETTERS * right:
        return _Skeleton(splits, usual, right_side=False)
    return None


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


# Characters closer together than this (in points) belong to one word.
WORD_GAP = 3.0
# Some papers set lines so tightly that the gap between two words is under
# WORD_GAP and nothing marks it. Measured on a real paper, gaps inside a word
# stay below a tenth of the type size and gaps between words start at an eighth.
TIGHT_WORD_GAP = 0.11
# (top, x0, x1, bottom, text, type size)
_Char = tuple[float, float, float, float, str, float]
# A space pdfium put in itself counts unless the two characters overlap by more than this.
GUESSED_SPACE_OVERLAP = 0.5
# pdfium's annotation subtype numbers (FPDF_ANNOT_*) for the kinds in MARK_SUBTYPES.
_PDFIUM_SUBTYPES = {
    1: "text",
    3: "freetext",
    4: "line",
    5: "square",
    6: "circle",
    7: "polygon",
    8: "polyline",
    9: "highlight",
    10: "underline",
    11: "squiggly",
    12: "strikeout",
    13: "stamp",
    15: "ink",
}

RawPage = tuple[int, float, float, list[dict], list[Annotation]]


def _pdfium_words(textpage, page_height: float) -> list[dict]:  # noqa: ANN001 (pdfium text page)
    """The words of one page with their boxes, measured from the top of the page.

    Built the way pdfplumber builds them, so the layout rules that follow see the
    same thing: characters are grouped into lines by their top edge, ordered left
    to right, and split into words at spaces and at gaps wider than WORD_GAP.
    """
    import ctypes

    import pypdfium2.raw as pdfium_raw

    left, right, bottom, top = (ctypes.c_double() for _ in range(4))
    rect = pdfium_raw.FS_RECTF()
    matrix = pdfium_raw.FS_MATRIX()
    # A space keeps its place in the line as a character with no text.
    chars: list[_Char] = []
    space_guessed = False
    for index in range(textpage.count_chars()):
        code = pdfium_raw.FPDFText_GetUnicode(textpage, index)
        if not code or code in (0xFFFE, 0xFFFF):
            continue
        char = "-" if code == 2 else chr(code)  # 2: pdfium's hyphen at a line end
        if pdfium_raw.FPDFText_IsGenerated(textpage, index) == 1:
            # A space pdfium worked out for itself, where the file has none. It is
            # checked against the real gap when the next character arrives.
            space_guessed = char == " "
            continue
        if char in "\r\n":
            continue
        # The "loose" box is the character's full cell (its advance width), which
        # is what pdfplumber reports. The tight box hugs the ink.
        if pdfium_raw.FPDFText_GetLooseCharBox(textpage, index, rect):
            x0, x1, y_bottom = rect.left, rect.right, rect.bottom
        elif pdfium_raw.FPDFText_GetCharBox(textpage, index, left, right, bottom, top):
            x0, x1, y_bottom = left.value, right.value, bottom.value
        else:
            continue
        # pdfplumber's character is as tall as the font size on the page, from its
        # bottom up. The size in the file is often 1, scaled up by the text matrix.
        size = pdfium_raw.FPDFText_GetFontSize(textpage, index)
        if pdfium_raw.FPDFText_GetMatrix(textpage, index, matrix):
            size *= math.hypot(matrix.c, matrix.d)
        if size <= 0:
            size = rect.top - rect.bottom
        char_bottom = page_height - y_bottom
        if space_guessed and chars:
            # pdfium drops control characters such as tabs, which some papers use
            # between words, and puts a space in their place. On a tightly set line
            # the gap that is left can be a fraction of a point, far less than
            # WORD_GAP, so the space is trusted unless the characters overlap.
            before = chars[-1]
            same_line = abs(before[3] - char_bottom) < LINE_TOLERANCE
            if same_line and x0 - before[2] > -GUESSED_SPACE_OVERLAP:
                edge = min(before[2], x0)
                chars.append((before[0], edge, edge, before[3], "", before[5]))
        space_guessed = False
        chars.append(
            (char_bottom - size, x0, x1, char_bottom, "" if char.isspace() else char, size)
        )

    # Lines: characters whose tops are within LINE_TOLERANCE of their neighbour's.
    chars.sort(key=lambda c: c[0])
    lines: list[list[_Char]] = []
    for char in chars:
        if lines and char[0] - lines[-1][-1][0] <= LINE_TOLERANCE:
            lines[-1].append(char)
        else:
            lines.append([char])

    words: list[dict] = []
    for line in lines:
        line.sort(key=lambda c: (c[1], c[4] != ""))
        gaps = [after[1] - before[2] for before, after in zip(line, line[1:], strict=False)]
        current: list[_Char] = []
        for position, char in enumerate(line):
            if not char[4]:  # a space ends the word
                if current:
                    words.append(_word_from(current))
                    current = []
                continue
            if current:
                gap = gaps[position - 1]
                if gap > WORD_GAP or _is_tight_word_gap(gap, char, current[-1], gaps, position - 1):
                    words.append(_word_from(current))
                    current = []
            current.append(char)
        if current:
            words.append(_word_from(current))
    return words


def _is_tight_word_gap(
    gap: float, char: _Char, before: _Char, gaps: list[float], index: int
) -> bool:
    """Whether a gap under WORD_GAP still separates two words.

    It must be large for the type size, and stand out from the gaps around it:
    a line set with wide letter-spacing has gaps this size between every letter.
    """
    if gap < TIGHT_WORD_GAP * min(char[5], before[5]):
        return False
    nearby = sorted(
        max(0.0, g) for k, g in enumerate(gaps[max(0, index - 5) : index + 6]) if g <= WORD_GAP
    )
    usual = nearby[len(nearby) // 2] if nearby else 0.0
    return gap > 2.5 * usual + 0.3


def _word_from(chars: list[_Char]) -> dict:
    return {
        "text": "".join(c[4] for c in chars),
        "x0": min(c[1] for c in chars),
        "x1": max(c[2] for c in chars),
        "top": min(c[0] for c in chars),
        "bottom": max(c[3] for c in chars),
    }


def _pdfium_annotations(page, number: int, page_height: float) -> list[Annotation]:  # noqa: ANN001
    import pypdfium2.raw as pdfium_raw

    found = []
    rect = pdfium_raw.FS_RECTF()
    for index in range(pdfium_raw.FPDFPage_GetAnnotCount(page)):
        annot = pdfium_raw.FPDFPage_GetAnnot(page, index)
        if not annot:
            continue
        try:
            subtype = _PDFIUM_SUBTYPES.get(pdfium_raw.FPDFAnnot_GetSubtype(annot))
            if subtype is None or not pdfium_raw.FPDFAnnot_GetRect(annot, rect):
                continue
            found.append(
                Annotation(
                    page=number,
                    subtype=subtype,
                    x0=float(min(rect.left, rect.right)),
                    x1=float(max(rect.left, rect.right)),
                    top=float(page_height - max(rect.top, rect.bottom)),
                    bottom=float(page_height - min(rect.top, rect.bottom)),
                )
            )
        finally:
            pdfium_raw.FPDFPage_CloseAnnot(annot)
    return found


def _raw_pages_pdfium(data: bytes, max_pages: int | None) -> list[RawPage]:
    """Words and marks of every page, read with pdfium (C code, fast)."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    try:
        raw_pages: list[RawPage] = []
        for index in range(len(pdf)):
            if max_pages is not None and index >= max_pages:
                break
            page = pdf[index]
            try:
                width, height = float(page.get_width()), float(page.get_height())
                textpage = page.get_textpage()
                try:
                    words = _pdfium_words(textpage, height)
                finally:
                    textpage.close()
                annots = _pdfium_annotations(page, index + 1, height)
            finally:
                page.close()
            raw_pages.append((index + 1, width, height, words, annots))
        return raw_pages
    finally:
        pdf.close()


def _raw_pages_pdfplumber(data: bytes, max_pages: int | None) -> list[RawPage]:
    """The same, read with pdfplumber (pure Python, about twenty times slower).

    Kept as the fallback for a file pdfium cannot open.
    """
    import pdfplumber

    try:
        pdf = pdfplumber.open(io.BytesIO(data))
    except Exception as exc:
        raise PdfError(f"The PDF could not be opened: {exc}") from exc
    raw_pages: list[RawPage] = []
    with pdf:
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
    return raw_pages


def read_pdf(data: bytes, max_pages: int | None = None, engine: str = "pdfium") -> PdfContent:
    """Read every page's lines (in reading order) and its annotations."""
    if not looks_like_pdf(data):
        raise PdfError("The file is not a PDF")
    content = PdfContent()
    if engine == "pdfium":
        try:
            raw_pages = _raw_pages_pdfium(data, max_pages)
        except Exception:  # pdfium raises its own error types
            raw_pages = _raw_pages_pdfplumber(data, max_pages)
    else:
        raw_pages = _raw_pages_pdfplumber(data, max_pages)

    raw_pages = _without_page_furniture(raw_pages)
    splits = {
        number: _find_column_split(words, width, height)
        for number, width, height, words, _ in raw_pages
    }
    found = sorted(value for value in splits.values() if value is not None)
    text_pages = sum(1 for _, _, _, words, _ in raw_pages if len(words) >= 40)
    # When most pages are two-column, a page where the gap was missed uses the usual one.
    usual = found[len(found) // 2] if text_pages and len(found) >= 0.6 * text_pages else None

    skeleton = None if usual is not None else _skeleton_column(raw_pages, text_pages)
    if skeleton is not None:
        content.unread_column = True

    for number, width, height, words, annots in raw_pages:
        if skeleton is not None:
            gap = skeleton.splits.get(number)
            if gap is None and _fits_split(words, height, skeleton.usual):
                gap = skeleton.usual
            if gap is not None:
                # Only the readable side is kept, as one column.
                words = [w for w in words if ((w["x0"] + w["x1"]) / 2 > gap) != skeleton.right_side]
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
