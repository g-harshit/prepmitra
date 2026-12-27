import pytest
from prepmitra_core.devtools.sample_pdfs import (
    SAMPLE_QUESTIONS,
    build_answer_key,
    build_paper,
    build_paper_with_drawn_second_language,
    build_response_sheet,
    build_two_column_paper,
)
from prepmitra_core.parsing.answer_key import key_coverage, key_from_paper, parse_answer_key
from prepmitra_core.parsing.ink import read_ink_marks
from prepmitra_core.parsing.questions import (
    detect_language,
    drop_hindi,
    hindi_is_garbled,
    parse_questions,
)
from prepmitra_core.parsing.response_sheet import parse_response_sheet
from prepmitra_core.parsing.ticks import match_annotations
from prepmitra_core.pdf.reader import Line, PdfError, Word, count_pages, read_pdf


def make_lines(texts, page=1, column=0):
    """Build reader lines from plain strings, one word per whitespace-separated token."""
    lines = []
    for row, text in enumerate(texts):
        words, x = [], 50.0
        for token in text.split():
            width = 6.0 * len(token)
            top = 100.0 + row * 16.0
            words.append(Word(text=token, x0=x, x1=x + width, top=top, bottom=top + 11.0))
            x += width + 4.0
        lines.append(Line(page=page, column=column, words=tuple(words)))
    return lines


def test_sample_paper_is_read_exactly():
    content = read_pdf(build_paper())
    assert content.page_count == 3
    assert content.scan_pages == []
    questions = parse_questions(content.lines)
    assert [q.number for q in questions] == [s.number for s in SAMPLE_QUESTIONS]
    for sample, parsed in zip(SAMPLE_QUESTIONS, questions, strict=True):
        assert parsed.text("en") == sample.text
        assert {k: v["en"] for k, v in parsed.options().items()} == sample.options
        assert parsed.confidence == 1.0
        assert parsed.text("hi") is None


def test_numbered_instructions_are_not_questions():
    questions = parse_questions(read_pdf(build_paper(with_instructions=True)).lines)
    assert questions[0].text("en").startswith("Consider the following statements about the Rajya")


def test_numbered_statements_stay_inside_their_question():
    lines = make_lines(
        [
            "1. Consider the following statements:",
            "1. First statement.",
            "2. Second statement.",
            "3. Third statement.",
            "Which of the above are correct?",
            "(a) 1 only (b) 2 only",
            "(c) 3 only (d) 1, 2 and 3",
            "2. Which river is the longest?",
            "(a) Ganga",
            "(b) Yamuna",
            "(c) Godavari",
            "(d) Narmada",
        ]
    )
    questions = parse_questions(lines)
    assert [q.number for q in questions] == [1, 2]
    assert "3. Third statement." in questions[0].text("en")
    assert questions[0].options()["d"]["en"] == "1, 2 and 3"
    assert questions[1].options()["c"]["en"] == "Godavari"


def test_option_look_alikes_inside_text_are_ignored():
    lines = make_lines(
        [
            "1. Under Section 3 (c) of the Act, which body decides?",
            "(a) The Union (b) The State",
            "(c) The Court (d) The Tribunal",
        ]
    )
    question = parse_questions(lines)[0]
    assert "(c) of the Act" in question.text("en")
    assert question.options()["c"]["en"] == "The Court"


def test_bilingual_paper_merges_both_versions():
    lines = make_lines(
        [
            "1. Which is the capital of India?",
            "(a) Mumbai (b) New Delhi",
            "(c) Kolkata (d) Chennai",
            "1. भारत की राजधानी कौन सी है?",
            "(a) मुंबई (b) नई दिल्ली",
            "(c) कोलकाता (d) चेन्नई",
            "2. Which is the largest state by area?",
            "(a) Rajasthan (b) Goa",
            "(c) Kerala (d) Sikkim",
            "2. क्षेत्रफल के अनुसार सबसे बड़ा राज्य कौन सा है?",
            "(a) राजस्थान (b) गोवा",
            "(c) केरल (d) सिक्किम",
        ]
    )
    questions = parse_questions(lines)
    assert [q.number for q in questions] == [1, 2]
    first = questions[0]
    assert first.text("en") == "Which is the capital of India?"
    assert first.text("hi") == "भारत की राजधानी कौन सी है?"
    assert first.options()["b"] == {"en": "New Delhi", "hi": "नई दिल्ली"}
    assert first.confidence == 1.0


def test_bilingual_two_column_order():
    # English column read first (questions 1-2), then the Hindi column (1-2).
    lines = make_lines(
        [
            "1. Capital of India?",
            "(a) A (b) B (c) C (d) D",
            "2. Capital of Nepal?",
            "(a) A (b) B (c) C (d) D",
        ]
    ) + make_lines(
        [
            "1. भारत की राजधानी?",
            "(a) क (b) ख (c) ग (d) घ",
            "2. नेपाल की राजधानी?",
            "(a) क (b) ख (c) ग (d) घ",
        ],
        column=1,
    )
    questions = parse_questions(lines)
    assert [q.number for q in questions] == [1, 2]
    assert questions[1].text("hi") == "नेपाल की राजधानी?"


def test_missing_options_lower_confidence():
    lines = make_lines(["1. A question with no options at all", "2. Next question", "(a) A (b) B"])
    questions = parse_questions(lines)
    assert all(q.confidence < 1.0 for q in questions)


def test_detect_language():
    assert detect_language("Which river?") == "en"
    assert detect_language("कौन सी नदी?") == "hi"
    assert detect_language("1234 ()") is None


def test_answer_key_formats():
    expected = {1: "b", 2: "c", 3: "a"}
    assert parse_answer_key("1. (b)\n2. (c)\n3. (a)", 100) == expected
    assert parse_answer_key("1 b 2 c 3 a", 100) == expected
    assert parse_answer_key("1) B   2) C   3) A", 100) == expected
    assert (
        parse_answer_key(
            "Q.1) Ans: (b) Explanation: Statement 1 is correct.\n"
            "Q.2) Ans: (c) The Act of 1935 said so.\nQ.3) Ans: (a)",
            100,
        )
        == expected
    )


def test_answer_key_from_sample_pdf():
    key = parse_answer_key(read_pdf(build_answer_key()).text, 100)
    assert key == {s.number: s.answer for s in SAMPLE_QUESTIONS}
    assert key_coverage(key, [s.number for s in SAMPLE_QUESTIONS]) == 1.0
    assert key_coverage({}, [1, 2]) == 0.0


def test_answer_key_ignores_numbers_beyond_the_paper():
    assert parse_answer_key("150. (a)\n1. (b)", 100) == {1: "b"}


def test_response_sheet_reads_chosen_not_correct_option():
    answers = parse_response_sheet(read_pdf(build_response_sheet()).text, 100)
    assert answers == {s.number: (s.chosen or "skipped") for s in SAMPLE_QUESTIONS}


def test_response_sheet_numeric_options():
    text = "Q.1 Your Answer: 2 Correct Answer: 3\nQ.2 Your Answer: -- Correct Answer: 1"
    assert parse_response_sheet(text, 100) == {1: "b", 2: "skipped"}


def test_highlight_annotations_map_to_options():
    content = read_pdf(build_paper(mark_chosen=True))
    questions = parse_questions(content.lines)
    marks = match_annotations(content.annotations, {q.number: q.layout() for q in questions})
    assert {n: m.option for n, m in marks.items()} == {
        s.number: s.chosen for s in SAMPLE_QUESTIONS if s.chosen
    }
    assert all(m.confidence >= 0.5 for m in marks.values())


def test_unmarked_paper_has_no_annotations():
    assert read_pdf(build_paper()).annotations == []


def test_not_a_pdf():
    with pytest.raises(PdfError):
        read_pdf(b"hello, this is not a pdf")
    with pytest.raises(PdfError):
        count_pages(b"<html></html>")
    assert count_pages(build_answer_key()) == 1


def test_assertion_and_reason_letters_are_not_options():
    lines = make_lines(
        [
            "1. Given below are two statements, one labelled as Assertion",
            "(A) and the other as Reason (R).",
            "Assertion (A): The President is a part of Parliament.",
            "Reason (R): A bill needs the assent of the President.",
            "Select the correct answer using the code given below:",
            "(a) (A) is true but (R) is false",
            "(b) Both (A) and (R) are true but (R) is not the correct",
            "explanation of (A)",
            "(c) (A) is false but (R) is true",
            "(d) Both (A) and (R) are true and (R) is the correct",
            "explanation of (A)",
        ]
    )
    question = parse_questions(lines)[0]
    assert question.text("en").endswith("using the code given below:")
    assert "(A) and the other as Reason (R)." in question.text("en")
    assert question.options()["a"]["en"] == "(A) is true but (R) is false"
    assert question.options()["b"]["en"].endswith("explanation of (A)")
    assert question.confidence == 1.0


def test_options_set_out_across_then_down():
    lines = make_lines(
        [
            "1. Which of the following is used in a fire alarm?",
            "(a) Photo cell (c) Solar cell",
            "(b) Water (d) None of the above",
            "2. Which answer mentions two others?",
            "(a) Red",
            "(b) Blue",
            "(c) Both (a) and (b)",
            "(d) Neither",
        ]
    )
    first, second = parse_questions(lines)
    assert {k: v["en"] for k, v in first.options().items()} == {
        "a": "Photo cell",
        "b": "Water",
        "c": "Solar cell",
        "d": "None of the above",
    }
    assert second.options()["c"]["en"] == "Both (a) and (b)"
    assert second.options()["d"]["en"] == "Neither"


def side_by_side_lines():
    """English in the left column, Hindi in the right, over two pages. English
    question 2 runs on to the next page, past the Hindi column."""
    english_1 = make_lines(
        [
            "1. Which is the capital of India and the seat of its government?",
            "(a) Mumbai (b) New Delhi",
            "(c) Kolkata (d) Chennai",
            "2. Match the lists and choose the answer from the codes below.",
            "A B C D",
            "(a) 3 4 2 1",
            "(b) 1 2 3 4",
            "(c) 4 3 1 2",
        ],
        page=1,
        column=0,
    )
    hindi_1 = make_lines(
        [
            "1. भारत की राजधानी और उसकी सरकार का मुख्यालय कौन सा है?",
            "(a) मुंबई (b) नई दिल्ली",
            "(c) कोलकाता (d) चेन्नई",
            "2. सूचियों को सुमेलित कीजिए और नीचे दिए गए कूट से उत्तर चुनिए।",
            "A B C D",
            "(a) 3 4 2 1",
            "(b) 1 2 3 4",
            "(c) 4 3 1 2",
        ],
        page=1,
        column=1,
    )
    english_2 = make_lines(
        [
            "(d) 2 1 4 3",
            "3. Which is the largest state of India by area today?",
            "(a) Rajasthan (b) Goa",
            "(c) Kerala (d) Sikkim",
        ],
        page=2,
        column=0,
    )
    hindi_2 = make_lines(
        [
            "(d) 2 1 4 3",
            "3. क्षेत्रफल के अनुसार भारत का सबसे बड़ा राज्य कौन सा है?",
            "(a) राजस्थान (b) गोवा",
            "(c) केरल (d) सिक्किम",
        ],
        page=2,
        column=1,
    )
    return english_1 + hindi_1 + english_2 + hindi_2


def test_side_by_side_languages_are_read_separately():
    questions = parse_questions(side_by_side_lines())
    assert [q.number for q in questions] == [1, 2, 3]
    second = questions[1]
    english = second.text("en") + " ".join(v["en"] for v in second.options().values())
    assert detect_language(english) == "en"
    assert not any("\u0900" <= ch <= "\u097f" for ch in english), (
        "Hindi leaked into the English version"
    )
    assert second.options()["d"] == {"en": "2 1 4 3", "hi": "2 1 4 3"}
    assert second.text("hi").startswith("सूचियों को सुमेलित")
    assert all(q.confidence == 1.0 for q in questions)


def test_unreadable_hindi_is_dropped_in_favour_of_english():
    clean = parse_questions(side_by_side_lines())
    assert hindi_is_garbled(clean) is False

    garbled_lines = []
    for line in side_by_side_lines():
        if line.column == 1:
            words = tuple(
                Word(w.text.replace("ा", "ाी").replace("र", "\ufffd"), w.x0, w.x1, w.top, w.bottom)
                for w in line.words
            )
            line = Line(page=line.page, column=line.column, words=words)
        garbled_lines.append(line)
    garbled = parse_questions(garbled_lines)
    assert hindi_is_garbled(garbled) is True
    kept = drop_hindi(garbled)
    assert [q.number for q in kept] == [1, 2, 3]
    assert all(set(q.versions) == {"en"} for q in kept)


def test_two_column_pdf_with_a_footer_across_the_gap():
    content = read_pdf(build_two_column_paper(pages=3, per_column=5))
    assert {(line.page, line.column) for line in content.lines} == {
        (p, c) for p in (1, 2, 3) for c in (0, 1)
    }
    text = content.text
    assert "Phone:" not in text and "SAMPLE INSTITUTE" not in text, (
        "headers and footers are removed"
    )
    questions = parse_questions(content.lines)
    assert [q.number for q in questions] == list(range(1, 31))
    for q in questions:
        assert q.confidence == 1.0
        assert q.options() == {
            "a": {"en": f"Alpha {q.number}"},
            "b": {"en": f"Beta {q.number}"},
            "c": {"en": f"Gamma {q.number}"},
            "d": {"en": f"Delta {q.number}"},
        }
        assert q.text("en").endswith(f"number {q.number} in this two-column paper?")


def test_single_column_pdf_is_not_split():
    content = read_pdf(build_paper())
    assert {line.column for line in content.lines} == {0}


def test_answer_key_printed_after_the_questions():
    content = read_pdf(build_paper(with_answers=True))
    questions = parse_questions(content.lines)
    assert [q.number for q in questions] == list(range(1, 13))
    assert all(q.confidence == 1.0 for q in questions)
    key = key_from_paper(content.lines, max(q.page for q in questions), 100)
    # The explanations mention "79 (d)" and "3 (a)", which must not be taken as answers.
    assert key == {s.number: s.answer for s in SAMPLE_QUESTIONS}
    assert key_from_paper(read_pdf(build_paper()).lines, 3, 100) == {}


def test_coloured_pen_marks_are_read_and_red_corrections_ignored():
    data = build_paper(pen_marks=True)
    content = read_pdf(data)
    assert content.annotations == [], "pen marks are drawn into the page, not stored as annotations"
    questions = parse_questions(content.lines)
    assert [q.number for q in questions] == [s.number for s in SAMPLE_QUESTIONS], (
        "ink does not disturb reading"
    )

    result = read_ink_marks(data, {q.number: q.layout() for q in questions})
    assert {n: m.option for n, m in result.marks.items()} == {
        s.number: s.chosen for s in SAMPLE_QUESTIONS if s.chosen
    }
    assert all(m.confidence == 0.9 for m in result.marks.values())
    assert result.red_ignored is True


def test_a_paper_without_pen_marks_has_none():
    data = build_paper()
    questions = parse_questions(read_pdf(data).lines)
    result = read_ink_marks(data, {q.number: q.layout() for q in questions})
    assert result.marks == {} and result.red_ignored is False


def test_a_second_language_stored_as_drawings_is_left_out():
    """Only the bones of the second column can be read: numbers and option letters.

    Without care they land on the ends of the English lines, as in
    "Consider the following statements- 7." and "2 Only (a) (b)".
    """
    content = read_pdf(build_paper_with_drawn_second_language(pages=3, per_page=4))
    assert content.unread_column is True
    questions = parse_questions(content.lines)
    assert [q.number for q in questions] == list(range(1, 13))
    for question in questions:
        assert list(question.versions) == ["en"]
        version = question.versions["en"]
        text = " ".join(version.text_lines)
        assert "Consider the following statements-" in text
        assert not text.rstrip().endswith(f"{question.number}.")
        assert "UNFCCC" not in text
        assert {key: version.option_text(key) for key in "abcd"} == {
            "a": "1 Only",
            "b": "2 Only",
            "c": "Both 1 and 2",
            "d": "Neither 1 nor 2",
        }


def test_ordinary_papers_are_not_taken_for_one_with_a_drawn_language():
    assert read_pdf(build_paper()).unread_column is False
    assert read_pdf(build_two_column_paper(pages=3, per_column=5)).unread_column is False


def _questions_from(draw) -> list:
    """Parse a one-page PDF drawn by ``draw(pdf)`` (a reportlab canvas, 9 pt Helvetica)."""
    import io

    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(595, 842))
    pdf.setFont("Helvetica", 9)
    # Enough ordinary questions that the page is not taken for a cover.
    y = 800
    for number in range(1, 4):
        pdf.drawString(60, y, f"{number}. Which of these is right for sample question {number}?")
        for row, option in enumerate(["(a) Alpha", "(b) Beta", "(c) Gamma", "(d) Delta"]):
            pdf.drawString(80, y - 13 * (row + 1), option)
        y -= 80
    draw(pdf, y)
    pdf.save()
    return parse_questions(read_pdf(buffer.getvalue()).lines)


def test_an_option_letter_without_its_closing_bracket_is_still_an_option():
    def draw(pdf, y):
        pdf.drawString(60, y, "4. Which one of the following statements is correct?")
        pdf.drawString(80, y - 13, "(a) Trade winds blow from high pressure belts towards")
        pdf.drawString(98, y - 26, "the Mediterranean Sea.")
        pdf.drawString(80, y - 39, "(b Roaring Forties winds are related only to the Indian Ocean.")
        pdf.drawString(80, y - 52, "(c) The rotation of the Earth deflects winds (b or otherwise).")
        pdf.drawString(80, y - 65, "(d) All the statements are correct.")

    version = _questions_from(draw)[3].versions["en"]
    assert version.complete
    assert version.option_text("a").endswith("the Mediterranean Sea.")
    assert version.option_text("b").startswith("Roaring Forties winds")
    # "(b" inside a sentence, away from where the option letters stand, is text.
    assert version.option_text("c").endswith("(b or otherwise).")
    assert version.option_boxes["b"][0].x0 == version.option_boxes["a"][0].x0


def test_the_last_option_printed_with_a_letter_already_used_is_still_read():
    def draw(pdf, y):
        pdf.drawString(60, y, "4. Choose the correct statement(s) :")
        pdf.drawString(80, y - 13, "(a) 1 Only")
        pdf.drawString(200, y - 13, "(b) 2 Only")
        pdf.drawString(80, y - 26, "(c) 1 and 2 Both")
        pdf.drawString(200, y - 26, "(a) Neither 1 nor 2")  # misprint for (d)

    version = _questions_from(draw)[3].versions["en"]
    assert {key: version.option_text(key) for key in "abcd"} == {
        "a": "1 Only",
        "b": "2 Only",
        "c": "1 and 2 Both",
        "d": "Neither 1 nor 2",
    }


def test_option_letters_named_inside_an_option_stay_part_of_its_text():
    def draw(pdf, y):
        pdf.drawString(60, y, "4. Which of the statements is true?")
        pdf.drawString(80, y - 13, "(a) The first statement")
        pdf.drawString(80, y - 26, "(b) The second statement")
        pdf.drawString(80, y - 39, "(c) Both (a) and (b)")
        pdf.drawString(80, y - 52, "(d) Neither (a) nor (b)")

    version = _questions_from(draw)[3].versions["en"]
    assert version.option_text("c") == "Both (a) and (b)"
    assert version.option_text("d") == "Neither (a) nor (b)"
