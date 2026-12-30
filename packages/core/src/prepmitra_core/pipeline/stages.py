"""The pipeline stages. Each one can be run again safely.

Order of work for one mock:

    extract            -> status questions_ready   (waits for the user)
    capture_answers    -> status answers_ready     (waits for the user)
    prepare_key, tag   -> run alongside capture_answers
    finalize           -> status report_ready
    explain            -> fills in explanations after the report is ready
"""

from __future__ import annotations

import logging
from functools import partial

from prepmitra_ai import AIError, TagChoice
from sqlalchemy import select

from .. import jobs
from ..models import (
    AnswerKeyEntry,
    Explanation,
    Mock,
    MockFile,
    Question,
    QuestionType,
    Response,
    Topic,
    User,
)
from ..parsing.answer_key import key_coverage, key_from_paper, parse_answer_key
from ..parsing.ink import read_ink_marks
from ..parsing.questions import (
    ParsedQuestion,
    drop_hindi,
    hindi_is_garbled,
    parse_questions,
)
from ..parsing.response_sheet import SKIPPED, parse_response_sheet
from ..parsing.ticks import match_annotations
from ..pdf.reader import PdfContent, PdfError, read_pdf, render_page_png
from ..reports import build_results, score_mock
from ..scoring import WRONG
from .context import (
    PipelineContext,
    StageFailure,
    add_note,
    ask_together,
    chunks,
    question_input,
)

# Below this many questions the paper is treated as unreadable.
MIN_QUESTIONS = 5
KEY_BATCH = 10
TAG_BATCH = 20
# Confidence given to an AI key answer when two runs agree, and when they disagree.
KEY_AGREE, KEY_DISAGREE = 0.9, 0.4
# Answers and key entries below this are highlighted for the user to check.
LOW_CONFIDENCE = 0.7

log = logging.getLogger("prepmitra.pipeline")


def _file(mock: Mock, kind: str) -> MockFile | None:
    return next((f for f in mock.files if f.kind == kind), None)


# The text of the file read most recently. Reading the answers and preparing the
# key both parse the same paper, one after the other, and parsing a long paper
# takes minutes on a small server. One entry is enough, and it is small: text
# and positions only, not the file.
_last_read: tuple[tuple[str, int, int], PdfContent] | None = None


def _read(ctx: PipelineContext, file: MockFile, what: str) -> tuple[bytes, PdfContent]:
    global _last_read
    data = ctx.storage.get_bytes(file.storage_key)
    limit = ctx.settings.max_pages + 1
    cache_key = (file.storage_key, len(data), limit)
    if _last_read is not None and _last_read[0] == cache_key:
        content = _last_read[1]
    else:
        try:
            content = read_pdf(data, max_pages=limit)
        except PdfError as exc:
            raise StageFailure(f"The {what} could not be read: {exc}") from exc
        _last_read = (cache_key, content)
    if content.page_count > ctx.settings.max_pages:
        raise StageFailure(
            f"The {what} has more than {ctx.settings.max_pages} pages, which is the limit."
        )
    file.page_count = content.page_count
    return data, content


# ---------- stage: extract questions ----------


def run_extract(ctx: PipelineContext, mock: Mock) -> None:
    paper = _file(mock, "paper")
    if paper is None:
        raise StageFailure("No mock paper was uploaded.")
    data, content = _read(ctx, paper, "mock paper")
    expected = mock.exam_paper.question_count

    questions = parse_questions(content.lines)
    if hindi_is_garbled(questions):
        questions = drop_hindi(questions)
        add_note(
            mock,
            "The Hindi text in this PDF could not be read cleanly, so the English version of "
            "each question is used.",
        )
    if content.unread_column:
        add_note(
            mock,
            "One language in this PDF is stored as drawings, not text, so it could not be read. "
            "The other version of each question is used.",
        )
    parsed = {q.number: q for q in questions}
    vision: dict[int, dict] = {}

    scan_pages = content.scan_pages
    text_is_thin = len(parsed) < expected * 0.5
    if ctx.ai is not None and (scan_pages or text_is_thin):
        pages = scan_pages if scan_pages and not text_is_thin else [p.number for p in content.pages]
        vision = _extract_with_vision(ctx, mock, data, pages)
    elif scan_pages and ctx.ai is None:
        add_note(
            mock,
            f"{len(scan_pages)} scanned pages could not be read because AI is switched off.",
        )

    for existing in list(mock.questions):
        ctx.session.delete(existing)
    ctx.session.flush()

    numbers = sorted(set(parsed) | set(vision))
    for number in numbers:
        if number in parsed and (number not in vision or parsed[number].confidence >= 1.0):
            ctx.session.add(_question_from_text(mock, parsed[number]))
        else:
            ctx.session.add(_question_from_vision(mock, number, vision[number]))

    if len(numbers) < MIN_QUESTIONS:
        raise StageFailure(
            "The questions in this paper could not be read. "
            "Check that the file is the question paper and that its text is clear."
        )
    if len(numbers) != expected:
        add_note(
            mock,
            f"{len(numbers)} questions were found, but {mock.exam_paper.paper_name} "
            f"normally has {expected}. Carry on if this mock is shorter than a full paper.",
        )
    mock.status = "questions_ready"


def _extract_with_vision(
    ctx: PipelineContext, mock: Mock, data: bytes, pages: list[int]
) -> dict[int, dict]:
    """Read questions from page images, one page per call so the page is known."""
    assert ctx.ai is not None
    found: dict[int, dict] = {}
    failed_pages = 0
    for page in pages:
        try:
            result = ctx.ai.read_questions([render_page_png(data, page)])
        except AIError:
            failed_pages += 1
            continue
        ctx.log_usage(mock.id, result.usage)
        for item in result.data:
            entry = found.setdefault(item.number, {"page": page, "versions": {}})
            entry["versions"].setdefault(item.language, item)
    if failed_pages:
        add_note(mock, f"{failed_pages} pages could not be read by the AI model.")
    return found


def _question_from_text(mock: Mock, parsed: ParsedQuestion) -> Question:
    return Question(
        mock_id=mock.id,
        number=parsed.number,
        text_en=parsed.text("en"),
        text_hi=parsed.text("hi"),
        options=parsed.options(),
        confidence=parsed.confidence,
        page_number=parsed.page,
        layout=parsed.layout(),
        source="text",
    )


def _question_from_vision(mock: Mock, number: int, entry: dict) -> Question:
    versions = entry["versions"]
    options: dict[str, dict[str, str]] = {}
    for language, item in versions.items():
        for option in item.options:
            options.setdefault(option.key, {})[language] = option.text
    complete = all(key in options for key in ("a", "b", "c", "d"))
    return Question(
        mock_id=mock.id,
        number=number,
        text_en=versions["en"].text if "en" in versions else None,
        text_hi=versions["hi"].text if "hi" in versions else None,
        options=options,
        confidence=0.8 if complete else 0.4,
        page_number=entry["page"],
        layout=None,
        source="vision",
    )


# ---------- stage: capture the user's answers ----------


def run_capture_answers(ctx: PipelineContext, mock: Mock) -> None:
    questions = [q for q in mock.questions if not q.excluded]
    expected = mock.exam_paper.question_count
    # number -> (status, option, capture source, confidence)
    found: dict[int, tuple[str, str | None, str, float]] = {}
    source = "manual"

    sheet = _file(mock, "response_sheet")
    if sheet is not None:
        found = _answers_from_sheet(ctx, mock, sheet, max(expected, len(questions)))
        if found:
            source = "response_sheet"
        else:
            add_note(mock, "The response sheet could not be read, so tick marks were tried next.")

    if not found:
        found = _answers_from_ticks(ctx, mock, questions)
        if found:
            source = "tick_marks"

    for question in questions:
        status, option, capture_source, confidence = found.get(
            question.number, ("not_detected", None, "manual", 1.0)
        )
        response = question.response or Response(question_id=question.id)
        response.status = status
        response.chosen_option = option
        response.capture_source = capture_source
        response.confidence = confidence
        question.response = response

    mock.answers_source = source
    mock.status = "answers_ready"


def _answers_from_sheet(
    ctx: PipelineContext, mock: Mock, sheet: MockFile, question_count: int
) -> dict[int, tuple[str, str | None, str, float]]:
    try:
        data, content = _read(ctx, sheet, "response sheet")
    except StageFailure:
        return {}
    answers = parse_response_sheet(content.text, question_count)
    confidence = 1.0
    if len(answers) < question_count * 0.5 and ctx.ai is not None:
        text = content.text if len(content.text.strip()) > 200 else None
        images = [] if text else [render_page_png(data, p.number) for p in content.pages[:20]]
        try:
            result = ctx.ai.read_response_sheet(text, images)
        except AIError:
            result = None
        if result is not None:
            ctx.log_usage(mock.id, result.usage)
            ai_answers = {a.number: a.chosen for a in result.data}
            if len(ai_answers) > len(answers):
                answers, confidence = ai_answers, 0.85
    return {
        number: (
            ("skipped", None, "response_sheet", confidence)
            if chosen == SKIPPED
            else ("answered", chosen, "response_sheet", confidence)
        )
        for number, chosen in answers.items()
    }


def _answers_from_ticks(
    ctx: PipelineContext, mock: Mock, questions: list[Question]
) -> dict[int, tuple[str, str | None, str, float]]:
    paper = _file(mock, "paper")
    if paper is None:
        return {}
    try:
        data, content = _read(ctx, paper, "mock paper")
    except StageFailure:
        return {}

    found: dict[int, tuple[str, str | None, str, float]] = {}

    # 1. Marks added in a PDF app are stored in the file and read exactly.
    if content.annotations:
        layouts = {q.number: q.layout for q in questions if q.layout}
        for number, mark in match_annotations(content.annotations, layouts).items():
            if mark.option is None:
                found[number] = ("not_detected", None, "annotation", 0.0)
            else:
                found[number] = ("answered", mark.option, "annotation", mark.confidence)
        if any(status == "answered" for status, *_ in found.values()):
            return found
        found = {}

    # 2. Pen marks in coloured ink, drawn over a paper that still has its text.
    layouts = {q.number: q.layout for q in questions if q.layout and q.layout.get("options")}
    if layouts:
        ink = read_ink_marks(data, layouts)
        for number, mark in ink.marks.items():
            found[number] = ("answered", mark.option, "pen_mark", mark.confidence)
        if found:
            if ink.red_ignored:
                add_note(
                    mock,
                    "Marks in red were treated as corrections made while checking, and were "
                    "not counted as your answers.",
                )
            return found

    # 3. Pen marks on scanned pages need the AI model.
    scan_pages = set(content.scan_pages)
    if ctx.ai is None or not scan_pages:
        return found
    by_page: dict[int, list[int]] = {}
    for question in questions:
        if question.page_number in scan_pages:
            by_page.setdefault(question.page_number, []).append(question.number)
    for page, numbers in sorted(by_page.items()):
        try:
            result = ctx.ai.detect_marks(render_page_png(data, page), numbers)
        except AIError:
            continue
        ctx.log_usage(mock.id, result.usage)
        for mark in result.data:
            if mark.marked in ("a", "b", "c", "d"):
                found[mark.number] = ("answered", mark.marked, "pen_mark", mark.confidence)
    return found


# ---------- stage: answer key ----------


def run_prepare_key(ctx: PipelineContext, mock: Mock) -> None:
    questions = [q for q in mock.questions if not q.excluded]
    numbers = [q.number for q in questions]
    by_number = {q.number: q for q in questions}
    uploaded: dict[int, str] = {}

    key_file = _file(mock, "answer_key")
    if key_file is not None:
        try:
            _, content = _read(ctx, key_file, "answer key")
            uploaded = parse_answer_key(content.text, max(numbers, default=0))
        except StageFailure as exc:
            add_note(mock, str(exc))
        if key_coverage(uploaded, numbers) < 0.5:
            add_note(mock, "The uploaded answer key could not be read.")
            uploaded = {}

    in_paper = False
    if not uploaded:
        uploaded = _key_printed_in_paper(ctx, mock, questions)
        in_paper = bool(uploaded)

    for number, option in uploaded.items():
        if number in by_number:
            _set_key(by_number[number], option, "uploaded", 1.0, None)

    missing = [q for q in questions if q.number not in uploaded and not _user_set(q)]
    generated = 0
    if missing and ctx.ai is not None:
        generated = _generate_key(ctx, mock, missing)

    if uploaded:
        mock.key_source = "paper" if in_paper else "uploaded"
        if in_paper:
            add_note(mock, "The answer key printed at the end of the paper was used.")
        if generated:
            add_note(
                mock,
                f"The uploaded key had no answer for {generated} questions. "
                "AI answered those, and they are marked for you to check.",
            )
    elif generated:
        mock.key_source = "ai"
    else:
        mock.key_source = "none"
        add_note(
            mock,
            "There is no answer key for this mock. Set the correct option for each question "
            "in the question review.",
        )


def _key_printed_in_paper(
    ctx: PipelineContext, mock: Mock, questions: list[Question]
) -> dict[int, str]:
    """Use the answers printed after the questions, when the paper has them."""
    paper = _file(mock, "paper")
    pages = [q.page_number for q in questions if q.page_number]
    if paper is None or not pages:
        return {}
    try:
        _, content = _read(ctx, paper, "mock paper")
    except StageFailure:
        return {}
    numbers = [q.number for q in questions]
    key = key_from_paper(content.lines, max(pages), max(numbers))
    return key if key_coverage(key, numbers) >= 0.8 else {}


def _user_set(question: Question) -> bool:
    return question.key_entry is not None and question.key_entry.user_override


def _set_key(
    question: Question, option: str | None, source: str, confidence: float, reason: str | None
) -> None:
    if _user_set(question):
        return  # never overwrite an answer the user set
    entry = question.key_entry or AnswerKeyEntry(question_id=question.id, source=source)
    entry.correct_option = option
    entry.source = source
    entry.confidence = confidence
    entry.reason = reason
    question.key_entry = entry


def _generate_key(ctx: PipelineContext, mock: Mock, questions: list[Question]) -> int:
    """Answer each question in two independent runs. Agreement means high confidence."""
    assert ctx.ai is not None
    exam = mock.exam_paper.exam_name
    batches = chunks(questions, KEY_BATCH)
    # Two requests for each batch, all of them asked a few at a time.
    calls = [
        partial(ctx.ai.answer_questions, exam, [question_input(q) for q in batch])
        for batch in batches
        for _ in range(2)
    ]
    answers = dict(ask_together(calls, ctx.settings.ai_parallel_calls))
    generated = 0
    for position, batch in enumerate(batches):
        runs: list[dict[int, tuple[str, str]]] = []
        for result in (answers[2 * position], answers[2 * position + 1]):
            if isinstance(result, AIError):
                continue
            ctx.log_usage(mock.id, result.usage)
            runs.append({a.number: (a.correct, a.reason) for a in result.data})
        if not runs:
            continue
        for question in batch:
            first = runs[0].get(question.number)
            second = runs[1].get(question.number) if len(runs) > 1 else None
            answer = first or second
            if answer is None:
                continue
            agree = first is not None and second is not None and first[0] == second[0]
            _set_key(question, answer[0], "ai", KEY_AGREE if agree else KEY_DISAGREE, answer[1])
            generated += 1
    return generated


# ---------- stage: tagging ----------


NOT_TAGGED_NOTE = "questions could not be tagged with a topic."


def run_tag(ctx: PipelineContext, mock: Mock) -> None:
    if ctx.ai is None:
        return
    paper_id = mock.exam_paper_id
    topics = list(ctx.session.scalars(select(Topic).where(Topic.exam_paper_id == paper_id)))
    subtopics = sorted((t for t in topics if t.parent_id is not None), key=lambda t: t.slug)
    types = list(
        ctx.session.scalars(
            select(QuestionType)
            .where(QuestionType.exam_paper_id == paper_id)
            .order_by(QuestionType.position)
        )
    )
    if not subtopics or not types:
        return
    parents = {t.id: t for t in topics if t.parent_id is None}
    subtopic_choices = [
        TagChoice(slug=t.slug, name=f"{parents[t.parent_id].name} > {t.name}") for t in subtopics
    ]
    type_choices = [TagChoice(slug=t.slug, name=t.name, description=t.description) for t in types]
    subtopic_by_slug = {t.slug: t for t in subtopics}
    type_by_slug = {t.slug: t for t in types}

    # Only questions that still need a tag, so running the analysis again on a
    # report does not pay twice for the ones already sorted.
    questions = [
        q
        for q in mock.questions
        if not q.excluded and (q.topic_id is None or q.question_type_id is None)
    ]
    mock.notes = [n for n in (mock.notes or []) if not n.endswith(NOT_TAGGED_NOTE)]
    untagged = 0
    batches = chunks(questions, TAG_BATCH)
    exam = mock.exam_paper.exam_name
    calls = [
        partial(
            ctx.ai.tag_questions,
            exam,
            [question_input(q) for q in batch],
            subtopic_choices,
            type_choices,
        )
        for batch in batches
    ]
    results = dict(ask_together(calls, ctx.settings.ai_parallel_calls))
    for position, batch in enumerate(batches):
        result = results[position]
        if isinstance(result, AIError):
            log.warning("Tagging %d questions of mock %s failed: %s", len(batch), mock.id, result)
            untagged += len(batch)
            continue
        ctx.log_usage(mock.id, result.usage)
        tags = {t.number: t for t in result.data}
        for question in batch:
            tag = tags.get(question.number)
            if tag is None:
                untagged += 1
                continue
            subtopic = subtopic_by_slug.get(tag.subtopic)
            qtype = type_by_slug.get(tag.question_type)
            question.topic_id = subtopic.id if subtopic else None
            question.question_type_id = qtype.id if qtype else None
    if untagged:
        add_note(mock, f"{untagged} {NOT_TAGGED_NOTE}")


# ---------- stage: finalize ----------


def run_finalize(ctx: PipelineContext, mock: Mock) -> bool:
    """Score the mock. Returns False when the key or tags are still being prepared."""
    if jobs.has_unfinished(ctx.session, mock.id, [jobs.PREPARE_KEY, jobs.TAG]):
        return False
    mock.score = score_mock(mock).score
    mock.status = "report_ready"
    if ctx.ai is not None:
        jobs.enqueue(ctx.session, mock.id, jobs.EXPLAIN)
        jobs.enqueue(ctx.session, mock.id, jobs.BELIEFS)
    return True


# ---------- stage: explanations ----------


def run_explain(ctx: PipelineContext, mock: Mock) -> None:
    """Write explanations for wrong and guessed answers.

    Explanations for right answers and blank questions are written only when the
    user opens them. A user who leaves half the paper blank should not set off a
    hundred AI calls they never asked for.
    """
    if ctx.ai is None:
        return
    from ..services import store_explanation  # avoids an import cycle

    user = ctx.session.get(User, mock.user_id)
    language = user.explanation_language if user else "english"
    results = {r.number: r for r in build_results(mock)}
    wanted: list[tuple[Question, str]] = []
    for question in mock.questions:
        result = results.get(question.number)
        if result is None or result.correct is None:
            continue
        if result.outcome != WRONG and not result.guessed:
            continue
        already = any(
            e.language == language and e.correct_option == result.correct
            for e in question.explanations
        )
        if not already:
            wanted.append((question, result.correct))

    exam = mock.exam_paper.exam_name
    calls = [
        partial(ctx.ai.explain, exam, question_input(question), correct, language)  # type: ignore[arg-type]
        for question, correct in wanted
    ]
    # Each explanation is saved as soon as it is back, so the report fills in as they arrive.
    for position, written in ask_together(calls, ctx.settings.ai_parallel_calls):
        if isinstance(written, AIError):
            continue
        question, correct = wanted[position]
        store_explanation(ctx, mock, question, language, correct, written)
        ctx.session.commit()


# ---------- stage: beliefs to fix ----------


def run_beliefs(ctx: PipelineContext, mock: Mock) -> None:
    """Work out which statements the user took the wrong way. Extra to the report:
    a failure here leaves the report as it is."""
    if ctx.ai is None or mock.status != "report_ready":
        return
    from ..beliefs import build_for_mock  # avoids an import cycle

    build_for_mock(ctx, mock)


__all__ = [
    "LOW_CONFIDENCE",
    "Explanation",
    "run_capture_answers",
    "run_beliefs",
    "run_explain",
    "run_extract",
    "run_finalize",
    "run_prepare_key",
    "run_tag",
]
