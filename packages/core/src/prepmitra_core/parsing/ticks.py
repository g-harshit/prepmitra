"""Match PDF annotations (highlights, circles, ink) to the option they mark.

This covers ticks added in a PDF app, which are stored in the file and can be
read exactly. Pen marks on a scanned page are a different case, handled by the
AI model from page images.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..pdf.reader import Annotation

# An annotation further than this (in points) from every option is ignored.
MAX_DISTANCE = 14.0


@dataclass(frozen=True)
class DetectedMark:
    number: int
    option: str | None  # None when the marks on this question disagree
    confidence: float


def _distance(annotation: Annotation, box: dict) -> float:
    """Distance from the annotation's centre to an option's box. Zero if inside."""
    cx = (annotation.x0 + annotation.x1) / 2
    cy = (annotation.top + annotation.bottom) / 2
    dx = max(box["x0"] - cx, 0.0, cx - box["x1"])
    dy = max(box["top"] - cy, 0.0, cy - box["bottom"])
    return (dx * dx + dy * dy) ** 0.5


def match_annotations(
    annotations: list[Annotation], layouts: dict[int, dict]
) -> dict[int, DetectedMark]:
    """Return one detected mark per question that has an annotation on an option.

    ``layouts`` maps question number to the layout stored with the question:
    ``{"options": {"a": [{"page", "x0", "x1", "top", "bottom"}, ...], ...}}``.
    """
    hits: dict[int, dict[str, float]] = {}
    for annotation in annotations:
        best: tuple[float, int, str] | None = None
        for number, layout in layouts.items():
            for option, boxes in (layout or {}).get("options", {}).items():
                for box in boxes:
                    if box["page"] != annotation.page:
                        continue
                    distance = _distance(annotation, box)
                    if distance <= MAX_DISTANCE and (best is None or distance < best[0]):
                        best = (distance, number, option)
        if best is None:
            continue
        distance, number, option = best
        closeness = 1.0 - distance / (MAX_DISTANCE * 2)
        per_option = hits.setdefault(number, {})
        per_option[option] = max(per_option.get(option, 0.0), closeness)

    marks: dict[int, DetectedMark] = {}
    for number, per_option in hits.items():
        if len(per_option) == 1:
            option, closeness = next(iter(per_option.items()))
            marks[number] = DetectedMark(number, option, round(closeness, 2))
        else:
            # Two options marked on one question: leave the choice to the user.
            marks[number] = DetectedMark(number, None, 0.0)
    return marks
