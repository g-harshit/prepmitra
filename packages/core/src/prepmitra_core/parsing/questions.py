"""Turn the lines of a text-based paper into questions.

The parser handles English, Hindi and bilingual papers. In a bilingual paper
each question is printed twice with the same number, so numbering is tracked
per language and the two versions are merged into one question.

The hard part is telling a new question ("2. Which of the following...") from
a numbered statement inside a question ("2. The Governor may..."). A new
question is accepted only when its number follows the last question of that
language AND the current question already has its options, because statements
always come before the options.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..pdf.reader import Line, Word

OPTION_KEYS = ["a", "b", "c", "d"]

QUESTION_START = re.compile(
    r"^(?:Q(?:uestion|ues)?\.?\s*(?:No\.?\s*)?|प्रश्न\s*(?:संख्या\s*)?|प्र\.?\s*)?(\d{1,3})\s*[.)\]:]\s*(.*)$",
    re.IGNORECASE,
)
# "(a)" or "a)" at the start of a word; "A." only as a whole word.
OPTION_WORD = re.compile(r"^(?:\(([a-dA-D])\)|([a-dA-D])\)|([A-D])\.$)(.*)$")

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
LATIN = re.compile(r"[A-Za-z]")


def detect_language(text: str) -> str | None:
    """Return "hi", "en" or None when the text has no letters."""
    hindi = len(DEVANAGARI.findall(text))
    latin = len(LATIN.findall(text))
    if hindi == 0 and latin == 0:
        return None
    return "hi" if hindi > latin else "en"


@dataclass
class Box:
    page: int
    x0: float
    x1: float
    top: float
    bottom: float

    def as_dict(self) -> dict[str, float]:
        return {
            "page": self.page,
            "x0": round(self.x0, 1),
            "x1": round(self.x1, 1),
            "top": round(self.top, 1),
            "bottom": round(self.bottom, 1),
        }


@dataclass
class ParsedVersion:
    """One language version of a question."""

    number: int
    language: str
    page: int
    text_lines: list[str] = field(default_factory=list)
    options: dict[str, list[str]] = field(default_factory=dict)
    option_boxes: dict[str, list[Box]] = field(default_factory=dict)
    statements_seen: int = 0
    last_line: Line | None = None

    @property
    def text(self) -> str:
        return "\n".join(line for line in self.text_lines if line.strip()).strip()

    def option_text(self, key: str) -> str:
        return " ".join(part for part in self.options.get(key, []) if part).strip()

    @property
    def complete(self) -> bool:
        return all(key in self.options for key in OPTION_KEYS)

    @property
    def next_option(self) -> str | None:
        for key in OPTION_KEYS:
            if key not in self.options:
                return key
        return None

    @property
    def confidence(self) -> float:
        if not self.text:
            return 0.3
        if not self.complete:
            return 0.4
        if any(not self.option_text(key) for key in OPTION_KEYS):
            return 0.6
        return 1.0


@dataclass
class ParsedQuestion:
    number: int
    versions: dict[str, ParsedVersion]

    @property
    def page(self) -> int:
        return min(v.page for v in self.versions.values())

    @property
    def confidence(self) -> float:
        return min(v.confidence for v in self.versions.values())

    def text(self, language: str) -> str | None:
        version = self.versions.get(language)
        return version.text if version else None

    def options(self) -> dict[str, dict[str, str]]:
        merged: dict[str, dict[str, str]] = {}
        for key in OPTION_KEYS:
            entry = {
                language: version.option_text(key)
                for language, version in self.versions.items()
                if key in version.options
            }
            if entry:
                merged[key] = entry
        return merged

    def layout(self) -> dict:
        """Option positions from the first language version, for tick matching."""
        for language in ("en", "hi"):
            version = self.versions.get(language)
            if version and version.option_boxes:
                return {
                    "options": {
                        key: [box.as_dict() for box in boxes]
                        for key, boxes in version.option_boxes.items()
                    }
                }
        return {"options": {}}


def marker_style(lines: list[Line]) -> str:
    """Whether this paper letters its options in lower case, "(a)", or upper case, "(A)".

    Assertion-and-reason questions write "(A)" and "(R)" in their text. Knowing the
    paper's own style stops those being mistaken for option (a).
    """
    lower = upper = 0
    for line in lines:
        match = OPTION_WORD.match(line.words[0].text) if line.words else None
        if match:
            letter = match.group(1) or match.group(2) or match.group(3)
            if letter.islower():
                lower += 1
            else:
                upper += 1
    return "upper" if upper > lower else "lower"


# "(b" with its closing bracket missing: a misprint seen in real papers.
OPEN_OPTION_WORD = re.compile(r"^\(([b-dB-D])$")
# Two option letters count as set in the same column when their left edges are this close.
MARKER_ALIGNMENT = 4.0


def _option_markers(
    words: tuple[Word, ...],
    seen: set[str],
    style: str,
    marker_x: dict[str, float] | None = None,
):
    """Find the option markers on a line as (option key, word index, text after the marker).

    Options begin with (a) as the first word of a line. After that the other
    markers are accepted in any order, because some papers lay options out as
    "(a) ... (c) ..." over "(b) ... (d) ...". A marker for an option already
    read is ordinary text, such as the "(a)" in "Both (a) and (b)".

    ``marker_x`` gives the left edge of each marker already read for this
    question. It lets two kinds of misprint be recognised by where they sit:
    a marker without its closing bracket, and a marker carrying the wrong
    letter in the place of the one option still missing.
    """
    markers: list[tuple[str, int, str]] = []
    seen = set(seen)
    columns = list((marker_x or {}).values())

    def in_marker_column(word: Word) -> bool:
        return any(abs(word.x0 - x) <= MARKER_ALIGNMENT for x in columns)

    for index, word in enumerate(words):
        match = OPTION_WORD.match(word.text)
        remainder = match.group(4) if match else ""
        if match:
            letter = match.group(1) or match.group(2) or match.group(3)
        else:
            unclosed = OPEN_OPTION_WORD.match(word.text)
            if not unclosed or "a" not in seen:
                continue
            if index != 0 and not in_marker_column(word):
                continue  # "(b" in running text, as in "(b or c)"
            letter = unclosed.group(1)
        if letter.islower() != (style == "lower"):
            continue
        key = letter.lower()
        if key in seen:
            missing = [k for k in OPTION_KEYS if k not in seen]
            # The one option still to come, printed with a letter already used
            # and standing where an option letter stands.
            if not (match and len(missing) == 1 and in_marker_column(word)):
                continue
            key = missing[0]
        if "a" not in seen and (key != "a" or index != 0):
            continue
        markers.append((key, index, remainder))
        seen.add(key)
        columns.append(word.x0)
    return markers


def _box(page: int, words: list[Word]) -> Box:
    return Box(
        page=page,
        x0=min(w.x0 for w in words),
        x1=max(w.x1 for w in words),
        top=min(w.top for w in words),
        bottom=max(w.bottom for w in words),
    )


# A block of text whose smaller script is under this share is treated as one language.
MIXED_SHARE = 0.25


def _language_blocks(lines: list[Line]) -> list[tuple[str | None, list[Line]]]:
    """Group lines by page column and name each group's language.

    Returns "en", "hi", "mixed" (both scripts in real amounts) or None (hardly any text).
    """
    blocks: dict[tuple[int, int], list[Line]] = {}
    for line in lines:
        blocks.setdefault((line.page, line.column), []).append(line)
    named = []
    for block in blocks.values():
        text = " ".join(line.text for line in block)
        hindi = len(DEVANAGARI.findall(text))
        latin = len(LATIN.findall(text))
        if hindi + latin < 30:
            language = None
        elif min(hindi, latin) / (hindi + latin) > MIXED_SHARE:
            language = "mixed"
        else:
            language = "hi" if hindi > latin else "en"
        named.append((language, block))
    return named


def parse_questions(lines: list[Line]) -> list[ParsedQuestion]:
    """Read the questions out of a paper's lines, merging language versions by number."""
    style = marker_style(lines)
    blocks = _language_blocks(lines)
    languages = [language for language, _ in blocks]
    side_by_side = (
        "en" in languages and "hi" in languages and languages.count("mixed") <= 0.2 * len(languages)
    )
    if side_by_side:
        # English and Hindi sit in separate columns. Each language is read on its own,
        # so a question can never run on into the other language's column. Blocks
        # that mix both scripts, such as a cover page, are left out.
        finished: list[ParsedVersion] = []
        for wanted in ("en", "hi"):
            stream = [line for language, block in blocks if language == wanted for line in block]
            finished += _parse_stream(stream, style, wanted)
    else:
        finished = _parse_stream(lines, style, None)

    merged: dict[int, ParsedQuestion] = {}
    for version in finished:
        question = merged.setdefault(version.number, ParsedQuestion(version.number, {}))
        # Keep the first version seen for a language if a number repeats.
        question.versions.setdefault(version.language, version)
    return [merged[number] for number in sorted(merged)]


def _parse_stream(lines: list[Line], style: str, forced: str | None) -> list[ParsedVersion]:
    """Read one run of lines. With ``forced``, every question is taken to be in that language."""
    last_number: dict[str, int] = {}
    finished: list[ParsedVersion] = []
    current: ParsedVersion | None = None
    current_option: str | None = None

    for index, line in enumerate(lines):
        text = line.text.strip()
        if not text:
            continue

        start = QUESTION_START.match(text)
        if start:
            number = int(start.group(1))
            rest = start.group(2)
            following = lines[index + 1].text if index + 1 < len(lines) else ""
            language = forced or detect_language(rest) or detect_language(following) or "en"
            if number == 1 and last_number.get(language, 0) >= 2:
                # Numbering restarts at 1 after reaching 2 or more. If nothing collected
                # so far has options, what came before was numbered instructions.
                earlier = [v for v in [*finished, current] if v and v.language == language]
                if earlier and not any(v.options for v in earlier):
                    finished = [v for v in finished if v.language != language]
                    if current is not None and current.language == language:
                        current = None
                    del last_number[language]
            if _starts_question(number, language, current, last_number):
                if current is not None:
                    finished.append(current)
                current = ParsedVersion(number=number, language=language, page=line.page)
                current.text_lines.append(rest)
                current.last_line = line
                current_option = None
                last_number[language] = number
                continue
            if current is not None and not current.options:
                current.statements_seen += 1

        if current is None:
            continue  # cover page, instructions

        markers = _option_markers(
            line.words,
            set(current.options),
            style,
            {key: boxes[0].x0 for key, boxes in current.option_boxes.items() if boxes},
        )
        if markers:
            first_index = markers[0][1]
            leading = " ".join(w.text for w in line.words[:first_index]).strip()
            if leading:
                if current_option is None:
                    current.text_lines.append(leading)
                else:
                    current.options[current_option].append(leading)
            for position, (key, word_index, remainder) in enumerate(markers):
                end = markers[position + 1][1] if position + 1 < len(markers) else len(line.words)
                segment = list(line.words[word_index:end])
                parts = [remainder] if remainder else []
                parts += [w.text for w in segment[1:]]
                current.options[key] = [" ".join(parts).strip()]
                current.option_boxes[key] = [_box(line.page, segment)]
                current_option = key
            current.last_line = line
            continue

        # A plain continuation line.
        if current_option is None:
            current.text_lines.append(text)
            current.last_line = line
        elif _continues_option(current, current_option, line):
            current.options[current_option].append(text)
            current.option_boxes[current_option].append(_box(line.page, list(line.words)))
            current.last_line = line
        # Otherwise it is a footer, header or stray text after the last option: dropped.

    if current is not None:
        finished.append(current)
    return finished


def _starts_question(
    number: int,
    language: str,
    current: ParsedVersion | None,
    last_number: dict[str, int],
) -> bool:
    last = last_number.get(language)
    if current is None or last is None:
        # The first question overall, or the first in this language.
        return True
    if number != last + 1:
        return False
    if current.language != language or current.options:
        # Another language's question is open, or this one has reached its options.
        return True
    # No options yet: a statement numbered in sequence, unless the sequence breaks.
    return number != current.statements_seen + 1


def _continues_option(current: ParsedVersion, option: str, line: Line) -> bool:
    """Decide whether a line after an option belongs to that option."""
    previous = current.last_line
    if previous is None:
        return False
    if not current.complete:
        return True
    # Once all four options are read, only accept a line that visibly wraps from the last.
    if line.page != previous.page or line.column != previous.column:
        return False
    line_height = max(previous.bottom - previous.top, 6.0)
    return (line.top - previous.bottom) < line_height * 0.9


# Two vowel signs in a row never occur in real Hindi. Together with the Unicode
# "unknown character" mark, they show that a PDF's Hindi font did not convert to text.
_GARBLE = re.compile(r"\ufffd|[\u093e-\u094c]{2}")


def hindi_is_garbled(questions: list[ParsedQuestion]) -> bool:
    """Whether the paper's Hindi text came out of the PDF damaged."""
    text = " ".join(
        v.text + " " + " ".join(v.option_text(k) for k in OPTION_KEYS)
        for q in questions
        for language, v in q.versions.items()
        if language == "hi"
    )
    letters = len(DEVANAGARI.findall(text))
    if letters < 60:
        return False
    return len(_GARBLE.findall(text)) / letters > 0.01


def drop_hindi(questions: list[ParsedQuestion]) -> list[ParsedQuestion]:
    """Keep only the English version of each question that has one."""
    kept = []
    for question in questions:
        if "en" in question.versions:
            question.versions = {"en": question.versions["en"]}
            kept.append(question)
        elif any(v.options for v in question.versions.values()):
            kept.append(question)
    return kept
