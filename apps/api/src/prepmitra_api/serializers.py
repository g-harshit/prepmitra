"""Turn database rows into API responses."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from prepmitra_core.models import AnswerKeyEntry, Mock, Question, Response
from prepmitra_core.pipeline.stages import LOW_CONFIDENCE
from prepmitra_core.reports import marking_scheme, result_for
from prepmitra_core.scoring import max_score_for
from sqlalchemy import ColumnElement, and_, case, func, select
from sqlalchemy.orm import Session, object_session

from .schemas import KeyOut, MockCounts, MockOut, QuestionOut, ResponseOut


@dataclass(frozen=True)
class _Counted:
    counts: MockCounts
    graded: int  # kept questions that have an answer key


_NOTHING = _Counted(
    MockCounts(
        questions=0,
        excluded=0,
        low_confidence_questions=0,
        not_detected=0,
        low_confidence_answers=0,
    ),
    0,
)


def _count(session: Session, mock_ids: list[uuid.UUID]) -> dict[uuid.UUID, _Counted]:
    """Question counts for several mocks in one query.

    Counting in the database matters here: the list of mocks is the first thing a
    signed-in user sees, and loading every question of every mock to count them
    took seconds for a single 150-question mock.
    """
    if not mock_ids:
        return {}
    kept = Question.excluded.is_(False)

    def how_many(condition: ColumnElement[bool]) -> ColumnElement[int]:
        return func.coalesce(func.sum(case((condition, 1), else_=0)), 0)

    rows = session.execute(
        select(
            Question.mock_id,
            func.count(Question.id),
            how_many(Question.excluded.is_(True)),
            how_many(and_(kept, Question.confidence < LOW_CONFIDENCE)),
            how_many(and_(kept, Response.status == "not_detected")),
            how_many(
                and_(kept, Response.status == "answered", Response.confidence < LOW_CONFIDENCE)
            ),
            how_many(and_(kept, AnswerKeyEntry.correct_option.is_not(None))),
        )
        .outerjoin(Response, Response.question_id == Question.id)
        .outerjoin(AnswerKeyEntry, AnswerKeyEntry.question_id == Question.id)
        .where(Question.mock_id.in_(mock_ids))
        .group_by(Question.mock_id)
    )
    return {
        mock_id: _Counted(
            MockCounts(
                questions=total,
                excluded=excluded,
                low_confidence_questions=unsure,
                not_detected=not_detected,
                low_confidence_answers=unsure_answers,
            ),
            graded,
        )
        for mock_id, total, excluded, unsure, not_detected, unsure_answers, graded in rows
    }


def mocks_out(session: Session, mocks: list[Mock]) -> list[MockOut]:
    counted = _count(session, [mock.id for mock in mocks])
    return [_mock_out(mock, counted.get(mock.id, _NOTHING)) for mock in mocks]


def mock_out(mock: Mock) -> MockOut:
    session = object_session(mock)
    assert session is not None, "the mock must belong to a session"
    return mocks_out(session, [mock])[0]


def _mock_out(mock: Mock, counted: _Counted) -> MockOut:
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
        max_score=max_score_for(counted.graded, marking_scheme(mock)) if ready else None,
        notes=list(mock.notes or []),
        files=sorted(f.kind for f in mock.files),
        counts=counted.counts,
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
