"""Read pen marks drawn on a paper by looking at the rendered pages.

Candidates who solve a mock on a tablet strike through or tick the option they
choose. That ink is not a PDF annotation: it is drawn into the page. Printed
text is black, so coloured ink can be told apart from it by colour alone, with
no AI. The ink found on each option's "(a)" marker decides the answer.

Two habits are built in:

- Red ink is treated as corrections made while checking the answers, and is
  ignored whenever the paper also has marks in another colour.
- A mark in black or dark grey cannot be told apart from print and is not seen.
"""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageChops

from ..pdf.reader import PageRenderer
from .ticks import DetectedMark

SCALE = 2.0
# The area checked around an option's marker, in PDF points.
LEFT, RIGHT, ABOVE, BELOW = 6.0, 18.0, 4.0, 4.0
# Fewer coloured pixels than this (at SCALE) is noise, not a pen stroke.
MIN_INK = 30
# If most questions show ink on three or more options, the "ink" is coloured print.
PRINT_SHARE = 0.5
# Other colours win over red when they mark at least this many questions.
MIN_QUESTIONS_FOR_COLOUR = 5

CLEAR, DOUBTFUL = 0.9, 0.5


@dataclass(frozen=True)
class InkResult:
    marks: dict[int, DetectedMark]
    # True when red marks were present but left out as corrections.
    red_ignored: bool = False


def _ink_pixels(region: Image.Image) -> tuple[int, int]:
    """Count (red, other-coloured) ink pixels. Black and grey print counts as neither."""
    r, g, b = region.split()
    strongest_other = ImageChops.lighter(g, b)
    red = ImageChops.subtract(r, strongest_other).point(lambda v: 255 if v > 70 else 0)
    other = ImageChops.subtract(strongest_other, r).point(lambda v: 255 if v > 50 else 0)
    return red.histogram()[255], other.histogram()[255]


def _pick(counts: dict[str, int]) -> DetectedMark | None:
    """Turn per-option ink counts for one question into a mark, or None when unmarked."""
    marked = sorted(
        ((count, key) for key, count in counts.items() if count >= MIN_INK), reverse=True
    )
    if not marked:
        return None
    # One marked option is a clear answer. Two or more usually means a changed
    # answer: the heaviest mark is offered, flagged for the user to check.
    return DetectedMark(
        number=0, option=marked[0][1], confidence=CLEAR if len(marked) == 1 else DOUBTFUL
    )


def read_ink_marks(data: bytes, layouts: dict[int, dict]) -> InkResult:
    """Find the option marked in coloured ink for each question.

    ``layouts`` maps question number to the layout stored with the question:
    ``{"options": {"a": [{"page", "x0", "x1", "top", "bottom"}, ...], ...}}``.
    """
    red_counts: dict[int, dict[str, int]] = {}
    other_counts: dict[int, dict[str, int]] = {}

    # Group the option boxes by page, so only one page image is held at a time.
    # Sixty rendered pages kept together would need several hundred MB.
    by_page: dict[int, list[tuple[int, str, dict]]] = {}
    for number, layout in layouts.items():
        for key, boxes in (layout or {}).get("options", {}).items():
            if boxes:
                by_page.setdefault(boxes[0]["page"], []).append((number, key, boxes[0]))

    with PageRenderer(data) as renderer:
        for page in sorted(by_page):
            image = renderer.image(page, SCALE)
            for number, key, box in by_page[page]:
                region = image.crop(
                    (
                        int((box["x0"] - LEFT) * SCALE),
                        int((box["top"] - ABOVE) * SCALE),
                        int((box["x0"] + RIGHT) * SCALE),
                        int((box["bottom"] + BELOW) * SCALE),
                    )
                )
                red, other = _ink_pixels(region)
                red_counts.setdefault(number, {})[key] = red
                other_counts.setdefault(number, {})[key] = other
            image.close()

    def marks_from(counts: dict[int, dict[str, int]]) -> dict[int, DetectedMark]:
        found = {}
        crowded = 0
        for number, per_option in counts.items():
            if sum(1 for value in per_option.values() if value >= MIN_INK) >= 3:
                crowded += 1
            mark = _pick(per_option)
            if mark is not None:
                found[number] = DetectedMark(number, mark.option, mark.confidence)
        if counts and crowded > PRINT_SHARE * len(counts):
            return {}  # the paper prints its option letters in this colour
        return found

    other = marks_from(other_counts)
    red = marks_from(red_counts)
    if len(other) >= MIN_QUESTIONS_FOR_COLOUR or len(other) >= len(red):
        return InkResult(marks=other, red_ignored=bool(red) and bool(other))
    return InkResult(marks=red)
