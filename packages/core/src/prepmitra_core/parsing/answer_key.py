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


# A line that is nothing but a question number and its answer: "12. (b)".
ANSWER_LINE = re.compile(r"^(?:Q\.?\s*)?(\d{1,3})\s*[.):\-–]\s*\(?([a-dA-D])\)?\s*$")
# A short key section is read loosely; a long one has explanations that would mislead.
LOOSE_PAGE_LIMIT = 3


def key_from_paper(lines: list, last_question_page: int, question_count: int) -> dict[int, str]:
    """Find an answer key printed after the questions in the same PDF.

    Many mock papers end with answers and explanations. Lines that hold only a
    number and an option are trusted. Text inside explanations is not, because
    it mentions other numbers and options.
    """
    tail = [line for line in lines if line.page > last_question_page]
    if not tail:
        return {}
    found: dict[int, str] = {}
    for line in tail:
        match = ANSWER_LINE.match(line.text.strip())
        if match and 1 <= int(match.group(1)) <= question_count:
            found.setdefault(int(match.group(1)), match.group(2).lower())
    if found:
        return found
    if len({line.page for line in tail}) <= LOOSE_PAGE_LIMIT:
        return parse_answer_key("\n".join(line.text for line in tail), question_count)
    return {}
