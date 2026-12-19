"""Read an answer key out of the text of a key PDF.

Keys come as tables ("1 b  2 c"), lists ("1. (b)") or solution booklets
("Q.1) Ans: (b) Explanation..."). Several patterns are tried and the one that
finds the most question numbers wins.
"""

from __future__ import annotations

import re

_OPTION = r"([a-dA-D])"
PATTERNS = [
    # 12. (b)   12) (b)   Q12. (b)   12 (b)
    re.compile(rf"(?<![\d(])(\d{{1,3}})\s*[.):\-–]?\s*\({_OPTION}\)"),
    # 12. Ans: b   Q.12) Answer - (b)   12 Ans (b)
    re.compile(
        rf"(?<![\d(])(\d{{1,3}})\s*[.):\-–]?\s*(?:Ans(?:wer)?|उत्तर)\s*[.:\-–]?\s*\(?{_OPTION}\)?"
        rf"(?![A-Za-z])",
        re.IGNORECASE,
    ),
    # 12. b   12) b   12 - b   12: b
    re.compile(rf"(?<![\d(])(\d{{1,3}})\s*[.):\-–]\s*{_OPTION}(?![A-Za-z(])"),
    # 12 b  (tables)
    re.compile(rf"(?<![\d(.])(\d{{1,3}})\s+{_OPTION}(?![A-Za-z(.])"),
]


def parse_answer_key(text: str, question_count: int) -> dict[int, str]:
    """Return {question number: option}. Empty when no pattern fits well."""
    best: dict[int, str] = {}
    for pattern in PATTERNS:
        found: dict[int, str] = {}
        for match in pattern.finditer(text):
            number = int(match.group(1))
            if 1 <= number <= question_count and number not in found:
                found[number] = match.group(2).lower()
        if len(found) > len(best):
            best = found
    return best


def key_coverage(key: dict[int, str], numbers: list[int]) -> float:
    """Share of the paper's question numbers that the key covers."""
    if not numbers:
        return 0.0
    return sum(1 for n in numbers if n in key) / len(numbers)
