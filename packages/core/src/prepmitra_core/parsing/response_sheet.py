"""Read the user's chosen options out of the text of a response sheet.

Test platforms print response sheets in many layouts. This reader covers the
common "question block with a chosen-option line" layout without AI. When it
finds too little, the pipeline hands the sheet to the AI reader instead.
"""

from __future__ import annotations

import re

SKIPPED = "skipped"

QUESTION_BLOCK = re.compile(
    r"(?:Q(?:uestion|ues)?\.?\s*(?:No\.?|Number|ID)?\s*[:.\-]?\s*)(\d{1,3})\b", re.IGNORECASE
)
CHOSEN = re.compile(
    r"(?:chosen\s+option|your\s+answer|your\s+response|marked\s+answer|marked\s+option|"
    r"selected\s+option|selected\s+answer|you\s+marked|option\s+selected|response)"
    r"\s*[:\-–]?\s*"
    r"(\(?[a-dA-D1-4]\)?(?![A-Za-z0-9])|--+|n/?a\b|not\s+attempted|unattempted|"
    r"not\s+answered|skipped|none|blank)",
    re.IGNORECASE,
)
NOT_ATTEMPTED_STATUS = re.compile(
    r"status\s*[:\-–]?\s*(not\s+answered|not\s+attempted|unattempted|skipped|not\s+visited)",
    re.IGNORECASE,
)

_NUMERIC = {"1": "a", "2": "b", "3": "c", "4": "d"}


def _normalise(raw: str) -> str:
    value = raw.strip("() ").lower()
    if value in ("a", "b", "c", "d"):
        return value
    if value in _NUMERIC:
        return _NUMERIC[value]
    return SKIPPED


def parse_response_sheet(text: str, question_count: int) -> dict[int, str]:
    """Return {question number: "a".."d" or "skipped"}."""
    starts = [
        (m.start(), int(m.group(1)))
        for m in QUESTION_BLOCK.finditer(text)
        if 1 <= int(m.group(1)) <= question_count
    ]
    answers: dict[int, str] = {}
    for index, (position, number) in enumerate(starts):
        end = starts[index + 1][0] if index + 1 < len(starts) else len(text)
        block = text[position:end]
        if number in answers:
            continue
        chosen = CHOSEN.search(block)
        if chosen:
            answers[number] = _normalise(chosen.group(1))
        elif NOT_ATTEMPTED_STATUS.search(block):
            answers[number] = SKIPPED
    return answers
