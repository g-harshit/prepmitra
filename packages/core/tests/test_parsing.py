import pytest
from prepmitra_core.devtools.sample_pdfs import (
    SAMPLE_QUESTIONS,
    build_answer_key,
    build_paper,
    build_response_sheet,
)
from prepmitra_core.parsing.answer_key import key_coverage, parse_answer_key
from prepmitra_core.parsing.questions import detect_language, parse_questions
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
