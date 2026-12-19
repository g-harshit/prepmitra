"""Turn database rows into API responses."""

from __future__ import annotations

from prepmitra_core.models import Mock, Question
from prepmitra_core.pipeline.stages import LOW_CONFIDENCE
from prepmitra_core.reports import result_for, score_mock

from .schemas import KeyOut, MockCounts, MockOut, QuestionOut, ResponseOut


def mock_out(mock: Mock) -> MockOut:
    questions = list(mock.questions)
    active = [q for q in questions if not q.excluded]
    counts = MockCounts(
        questions=len(questions),
        excluded=len(questions) - len(active),
        low_confidence_questions=sum(1 for q in active if q.confidence < LOW_CONFIDENCE),
        not_detected=sum(1 for q in active if q.response and q.response.status == "not_detected"),
        low_confidence_answers=sum(
            1
            for q in active
            if q.response
            and q.response.status == "answered"
            and q.response.confidence < LOW_CONFIDENCE
        ),
    )
    ready = mock.status == "report_ready"
    return MockOut(
        id=mock.id,
        title=mock.title,
        provider_name=mock.provider_name,
        status=mock.status,
        failure_reason=mock.failure_reason,
        exam_name=mock.exam_paper.exam_name,
        paper_name=mock.exam_paper.paper_name,
        expected_questions=mock.exam_paper.question_count,
        key_source=mock.key_source,
        answers_source=mock.answers_source,
        score=mock.score if ready else None,
        max_score=score_mock(mock).max_score if ready else None,
        notes=list(mock.notes or []),
        files=sorted(f.kind for f in mock.files),
        counts=counts,
        created_at=mock.created_at,
    )


def question_out(
    question: Question, report_ready: bool, language: str | None = None
) -> QuestionOut:
    response = question.response
    key = question.key_entry
    result = result_for(question)
    return QuestionOut(
        id=question.id,
        number=question.number,
        text_en=question.text_en,
        text_hi=question.text_hi,
        options=question.options or {},
        excluded=question.excluded,
        confidence=question.confidence,
        page_number=question.page_number,
        source=question.source,
        topic=result.topic,
        subtopic=result.subtopic,
        question_type=result.question_type,
        response=(
            ResponseOut(
                status=response.status,  # type: ignore[arg-type]
                chosen_option=response.chosen_option,  # type: ignore[arg-type]
                guessed=response.guessed,
                capture_source=response.capture_source,
                confidence=response.confidence,
            )
            if response
            else None
        ),
        key=(
            KeyOut(
                correct_option=key.correct_option,  # type: ignore[arg-type]
                source=key.source,
                confidence=key.confidence,
                reason=key.reason,
                user_override=key.user_override,
            )
            if key and report_ready
            else None
        ),
        outcome=result.outcome if report_ready else None,
        has_explanation=any(
            e.language == language and key is not None and e.correct_option == key.correct_option
            for e in question.explanations
        ),
    )
