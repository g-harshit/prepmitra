"""Make small sample PDFs: a mock paper, its answer key and a response sheet.

Real mock papers are copyrighted and must not be committed, so tests and local
try-outs use these generated files instead. The questions are written for this
project. Run ``python -m prepmitra_core.devtools.sample_pdfs <folder>`` (or
``make sample``) to write the three files.

Needs ``reportlab``, which is a development dependency.
"""

from __future__ import annotations

import io
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SampleQuestion:
    number: int
    text: str
    options: dict[str, str]
    answer: str
    # The option a pretend candidate chose. None means skipped.
    chosen: str | None
    inline_options: bool = False


SAMPLE_QUESTIONS: list[SampleQuestion] = [
    SampleQuestion(
        1,
        "Consider the following statements about the Rajya Sabha:\n"
        "1. It is a permanent body and is not subject to dissolution.\n"
        "2. One-third of its members retire every second year.\n"
        "3. A Money Bill can be introduced in it.\n"
        "Which of the statements given above is/are correct?",
        {"a": "1 only", "b": "1 and 2 only", "c": "2 and 3 only", "d": "1, 2 and 3"},
        "b",
        "b",
        inline_options=True,
    ),
    SampleQuestion(
        2,
        "Which one of the following rivers flows through a rift valley?",
        {"a": "Godavari", "b": "Krishna", "c": "Narmada", "d": "Mahanadi"},
        "c",
        "a",
    ),
    SampleQuestion(
        3,
        "Consider the following pairs:\n"
        "1. Kaziranga : Assam\n"
        "2. Periyar : Kerala\n"
        "3. Ranthambore : Gujarat\n"
        "How many of the pairs given above are correctly matched?",
        {"a": "Only one", "b": "Only two", "c": "All three", "d": "None"},
        "b",
        "c",
    ),
    SampleQuestion(
        4,
        "The Battle of Plassey was fought in which year?",
        {"a": "1757", "b": "1764", "c": "1761", "d": "1773"},
        "a",
        "a",
        inline_options=True,
    ),
    SampleQuestion(
        5,
        "With reference to the Indian economy, consider the following statements:\n"
        "1. The repo rate is the rate at which the central bank lends to commercial banks.\n"
        "2. A rise in the repo rate usually makes loans cheaper.\n"
        "Which of the statements given above is/are correct?",
        {"a": "1 only", "b": "2 only", "c": "Both 1 and 2", "d": "Neither 1 nor 2"},
        "a",
        None,
    ),
    SampleQuestion(
        6,
        "Which gas is the most abundant in the Earth's atmosphere?",
        {"a": "Oxygen", "b": "Carbon dioxide", "c": "Argon", "d": "Nitrogen"},
        "d",
        "d",
    ),
    SampleQuestion(
        7,
        "Consider the following statements:\n"
        "Statement-I: Mangroves grow well in the intertidal zones of tropical coasts.\n"
        "Statement-II: Mangrove roots are adapted to saline and waterlogged soil.\n"
        "Which one of the following is correct in respect of the above statements?",
        {
            "a": "Both statements are correct and Statement-II explains Statement-I",
            "b": "Both statements are correct but Statement-II does not explain Statement-I",
            "c": "Statement-I is correct but Statement-II is incorrect",
            "d": "Statement-I is incorrect but Statement-II is correct",
        },
        "a",
        "b",
    ),
    SampleQuestion(
        8,
        "The Fundamental Duties were added to the Constitution of India by which amendment?",
        {
            "a": "42nd Amendment",
            "b": "44th Amendment",
            "c": "52nd Amendment",
            "d": "73rd Amendment",
        },
        "a",
        "a",
    ),
    SampleQuestion(
        9,
        "Which of the following is a greenhouse gas?",
        {"a": "Nitrogen", "b": "Methane", "c": "Oxygen", "d": "Argon"},
        "b",
        "b",
        inline_options=True,
    ),
    SampleQuestion(
        10,
        "Consider the following statements about the Himalayas:\n"
        "1. They are young fold mountains.\n"
        "2. They were formed by the collision of two continental plates.\n"
        "3. They are older than the Aravalli range.\n"
        "How many of the statements given above are correct?",
        {"a": "Only one", "b": "Only two", "c": "All three", "d": "None"},
        "b",
        "b",
    ),
    SampleQuestion(
        11,
        "Who was the first Governor-General of independent India?",
        {
            "a": "C. Rajagopalachari",
            "b": "Lord Mountbatten",
            "c": "Rajendra Prasad",
            "d": "Jawaharlal Nehru",
        },
        "b",
        "a",
    ),
    SampleQuestion(
        12,
        "Which organisation publishes the World Economic Outlook?",
        {
            "a": "World Bank",
            "b": "World Trade Organization",
            "c": "International Monetary Fund",
            "d": "World Economic Forum",
        },
        "c",
        None,
    ),
]

INSTRUCTIONS = [
    "1. This test booklet contains 12 questions.",
    "2. Each question has four options. Choose the one best option.",
    "3. Every question carries equal marks.",
    "4. There is a penalty for each wrong answer.",
]

PAGE_WIDTH, PAGE_HEIGHT = 595.0, 842.0
LEFT, TOP, BOTTOM = 60.0, 780.0, 70.0
LINE = 16.0
FONT, SIZE = "Helvetica", 11


def _canvas():  # noqa: ANN202
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(PAGE_WIDTH, PAGE_HEIGHT))
    pdf.setFont(FONT, SIZE)
    return buffer, pdf


def _stroke(pdf, x: float, y: float, colour: tuple[float, float, float]) -> None:  # noqa: ANN001
    pdf.saveState()
    pdf.setStrokeColorRGB(*colour)
    pdf.setLineWidth(1.4)
    pdf.line(x - 3, y - 4, x + 14, y + 11)
    pdf.restoreState()


def build_paper(
    questions: list[SampleQuestion] | None = None,
    with_instructions: bool = True,
    mark_chosen: bool = False,
    with_answers: bool = False,
    pen_marks: bool = False,
) -> bytes:
    """A text-based mock paper. With ``mark_chosen`` each chosen option is highlighted,
    the way a candidate would mark the paper in a PDF app."""
    questions = questions or SAMPLE_QUESTIONS
    buffer, pdf = _canvas()
    y = TOP

    def new_page() -> None:
        nonlocal y
        pdf.showPage()
        pdf.setFont(FONT, SIZE)
        y = TOP

    if with_instructions:
        pdf.drawString(LEFT, y, "SAMPLE MOCK TEST - GENERAL STUDIES PAPER I")
        y -= LINE * 2
        pdf.drawString(LEFT, y, "INSTRUCTIONS")
        y -= LINE
        for line in INSTRUCTIONS:
            pdf.drawString(LEFT, y, line)
            y -= LINE
        new_page()

    for question in questions:
        lines = question.text.split("\n")
        needed = (len(lines) + 5) * LINE
        if y - needed < BOTTOM:
            new_page()
        pdf.drawString(LEFT, y, f"{question.number}. {lines[0]}")
        y -= LINE
        for line in lines[1:]:
            pdf.drawString(LEFT + 14, y, line)
            y -= LINE

        def draw_option(key: str, x: float, at_y: float, q: SampleQuestion = question) -> None:
            text = f"({key}) {q.options[key]}"
            pdf.drawString(x, at_y, text)
            if mark_chosen and q.chosen == key:
                width = pdf.stringWidth(text, FONT, SIZE)
                pdf.highlightAnnotation(
                    "chosen", (x - 2, at_y - 3, x + width + 2, at_y + SIZE), relative=0
                )
            if pen_marks:
                # A blue stroke through the chosen option, as drawn with a stylus. Where the
                # answer was wrong, a red stroke through the right one, as when checking.
                if q.chosen == key:
                    _stroke(pdf, x, at_y, (0.1, 0.25, 0.85))
                elif q.chosen and q.answer == key:
                    _stroke(pdf, x, at_y, (0.85, 0.1, 0.1))

        if question.inline_options:
            draw_option("a", LEFT + 14, y)
            draw_option("b", LEFT + 250, y)
            y -= LINE
            draw_option("c", LEFT + 14, y)
            draw_option("d", LEFT + 250, y)
            y -= LINE
        else:
            for key in ("a", "b", "c", "d"):
                draw_option(key, LEFT + 14, y)
                y -= LINE
        y -= LINE
        pdf.setFont(FONT, 8)
        pdf.drawString(LEFT, 40, "Sample paper for testing. Not a real examination paper.")
        pdf.setFont(FONT, SIZE)

    if with_answers:
        # Many mock papers end with the answers and an explanation for each.
        new_page()
        pdf.drawString(LEFT, y, "ANSWERS AND EXPLANATIONS")
        y -= LINE * 2
        for question in questions:
            if y - LINE * 3 < BOTTOM:
                new_page()
            pdf.drawString(LEFT, y, f"{question.number}. ({question.answer})")
            y -= LINE
            pdf.drawString(
                LEFT + 14, y, "Explanation: see Article 79 (d) and Section 3 (a) of the notes."
            )
            y -= LINE * 1.5

    pdf.save()
    return buffer.getvalue()


def build_two_column_paper(pages: int = 3, per_column: int = 5) -> bytes:
    """A paper set in two columns with a narrow gap, a footer that runs across the
    gap, and a page number: the layout of many coaching-institute mocks."""
    buffer, pdf = _canvas()
    pdf.setFont(FONT, 9)
    number = 0
    for page in range(1, pages + 1):
        pdf.drawCentredString(PAGE_WIDTH / 2, 800, "SAMPLE INSTITUTE OPEN MOCK TEST")
        for column_x in (58.0, 312.0):
            y = 760.0
            for _ in range(per_column):
                number += 1
                pdf.drawString(
                    column_x, y, f"{number}. Which of these is the right answer to sample question"
                )
                y -= 12
                pdf.drawString(column_x + 18, y, f"number {number} in this two-column paper?")
                y -= 14
                pdf.drawString(column_x + 22, y, f"(a) Alpha {number}")
                pdf.drawString(column_x + 130, y, f"(c) Gamma {number}")
                y -= 12
                pdf.drawString(column_x + 22, y, f"(b) Beta {number}")
                pdf.drawString(column_x + 130, y, f"(d) Delta {number}")
                y -= 26
        pdf.drawCentredString(
            PAGE_WIDTH / 2,
            48,
            "Sample Institute, 12 Example Road :: Phone: 0000000000 :: e-mail: care@example.org",
        )
        pdf.drawCentredString(PAGE_WIDTH / 2, 30, str(page))
        pdf.showPage()
        pdf.setFont(FONT, 9)
    pdf.save()
    return buffer.getvalue()


def build_paper_with_drawn_second_language(pages: int = 3, per_page: int = 4) -> bytes:
    """A bilingual paper whose second language is stored as drawings, not text.

    English is in the left half. Of the right half only what is real text can be
    read: the question numbers, the option letters and the odd English term.
    """
    buffer, pdf = _canvas()
    pdf.setFont(FONT, 9)
    left, right = 58.0, 312.0
    number = 0
    for page in range(1, pages + 1):
        y = 770.0
        for _ in range(per_page):
            number += 1
            # The number hangs a little above the line, as in the real paper.
            pdf.drawString(left, y + 5, f"{number}.")
            pdf.drawString(left + 20, y, "Consider the following statements-")
            pdf.drawString(right, y, f"{number}.")
            y -= 13
            pdf.drawString(left + 20, y, f"1. First statement about sample topic {number}.")
            y -= 13
            pdf.drawString(left + 20, y, f"2. Second statement about sample topic {number}.")
            if number % 3 == 0:
                pdf.drawString(right + 60, y, "UNFCCC")
            y -= 13
            pdf.drawString(left + 20, y, "Which of the above statements is/are")
            y -= 13
            pdf.drawString(left + 20, y, "correct?")
            y -= 15
            pdf.drawString(left + 20, y, "(a) 1 Only")
            pdf.drawString(left + 120, y, "(b) 2 Only")
            pdf.drawString(right + 20, y, "(a)")
            pdf.drawString(right + 120, y, "(b)")
            y -= 13
            pdf.drawString(left + 20, y, "(c) Both 1 and 2")
            pdf.drawString(left + 120, y, "(d) Neither 1 nor 2")
            pdf.drawString(right + 20, y, "(c)")
            pdf.drawString(right + 120, y, "(d)")
            y -= 30
        pdf.drawCentredString(PAGE_WIDTH / 2, 30, str(page))
        pdf.showPage()
        pdf.setFont(FONT, 9)
    pdf.save()
    return buffer.getvalue()


def build_answer_key(questions: list[SampleQuestion] | None = None) -> bytes:
    questions = questions or SAMPLE_QUESTIONS
    buffer, pdf = _canvas()
    y = TOP
    pdf.drawString(LEFT, y, "ANSWER KEY")
    y -= LINE * 2
    for question in questions:
        pdf.drawString(LEFT, y, f"{question.number}. ({question.answer})")
        y -= LINE
    pdf.save()
    return buffer.getvalue()


def build_response_sheet(questions: list[SampleQuestion] | None = None) -> bytes:
    questions = questions or SAMPLE_QUESTIONS
    buffer, pdf = _canvas()
    y = TOP
    pdf.drawString(LEFT, y, "Candidate Response Sheet")
    y -= LINE * 2
    for question in questions:
        if y - LINE * 4 < BOTTOM:
            pdf.showPage()
            pdf.setFont(FONT, SIZE)
            y = TOP
        pdf.drawString(LEFT, y, f"Question No. {question.number}")
        y -= LINE
        status = "Answered" if question.chosen else "Not Answered"
        pdf.drawString(LEFT + 14, y, f"Status : {status}")
        y -= LINE
        chosen = question.chosen.upper() if question.chosen else "--"
        pdf.drawString(LEFT + 14, y, f"Chosen Option : {chosen}")
        y -= LINE
        pdf.drawString(LEFT + 14, y, f"Correct Option : {question.answer.upper()}")
        y -= LINE * 2
    pdf.save()
    return buffer.getvalue()


def main() -> None:
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else ".data/samples")
    folder.mkdir(parents=True, exist_ok=True)
    files = {
        "sample-paper.pdf": build_paper(),
        "sample-paper-marked.pdf": build_paper(mark_chosen=True),
        "sample-paper-with-answers.pdf": build_paper(with_answers=True),
        "sample-paper-pen-marks.pdf": build_paper(pen_marks=True),
        "sample-answer-key.pdf": build_answer_key(),
        "sample-response-sheet.pdf": build_response_sheet(),
    }
    for name, data in files.items():
        (folder / name).write_bytes(data)
        print(f"wrote {folder / name}")


if __name__ == "__main__":
    main()
