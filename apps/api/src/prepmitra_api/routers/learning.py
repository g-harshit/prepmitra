"""Explanations, related practice questions and feedback."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from prepmitra_ai import AIError
from prepmitra_core.models import Feedback, PracticeAttempt, PracticeQuestion, User
from prepmitra_core.pipeline.context import PipelineContext
from prepmitra_core.services import ensure_explanation, generate_practice
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import current_user, get_context, get_session, owned_question
from ..schemas import (
    ExplanationLanguage,
    ExplanationOut,
    FeedbackIn,
    PracticeAttemptIn,
    PracticeAttemptOut,
    PracticeQuestionOut,
)

router = APIRouter(tags=["learning"])


def _require_report(status: str) -> None:
    if status != "report_ready":
        raise HTTPException(409, "This is available once the report is ready.")


@router.get("/questions/{question_id}/explanation", response_model=ExplanationOut)
def read_explanation(
    question_id: uuid.UUID,
    language: ExplanationLanguage | None = None,
    ctx: PipelineContext = Depends(get_context),
    user: User = Depends(current_user),
) -> ExplanationOut:
    """Return the explanation in the user's language, writing it if needed."""
    mock, question = owned_question(ctx.session, user, question_id)
    _require_report(mock.status)
    try:
        explanation = ensure_explanation(ctx, mock, question, language or user.explanation_language)
    except AIError as exc:
        raise HTTPException(503, str(exc)) from exc
    return ExplanationOut(
        language=explanation.language,
        correct_option=explanation.correct_option,
        summary=explanation.body.get("summary", ""),
        options=explanation.body.get("options", []),
    )


def _practice_out(row: PracticeQuestion, user: User) -> PracticeQuestionOut:
    mine = [a for a in row.attempts if a.user_id == user.id]
    latest = max(mine, key=lambda a: a.created_at) if mine else None
    return PracticeQuestionOut(
        id=row.id,
        concept=row.concept,
        text=row.text,
        options=row.options,
        attempt=(
            {
                "chosen_option": latest.chosen_option,
                "correct": latest.correct,
                "correct_option": row.correct_option,
                "explanation": row.explanation,
            }
            if latest
            else None
        ),
    )


@router.post("/questions/{question_id}/practice", response_model=list[PracticeQuestionOut])
def related_practice(
    question_id: uuid.UUID,
    ctx: PipelineContext = Depends(get_context),
    user: User = Depends(current_user),
) -> list[PracticeQuestionOut]:
    """Practice questions on the concepts in this question's other options.

    These are practice questions. They are not predictions of the real exam.
    """
    mock, question = owned_question(ctx.session, user, question_id)
    _require_report(mock.status)
    try:
        rows = generate_practice(ctx, mock, question)
    except AIError as exc:
        raise HTTPException(503, str(exc)) from exc
    return [_practice_out(row, user) for row in rows]


@router.post("/practice/{practice_id}/attempts", response_model=PracticeAttemptOut)
def attempt_practice(
    practice_id: uuid.UUID,
    body: PracticeAttemptIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> PracticeAttemptOut:
    row = session.scalar(select(PracticeQuestion).where(PracticeQuestion.id == practice_id))
    if row is None:
        raise HTTPException(404, "Practice question not found.")
    owned_question(session, user, row.parent_question_id)
    correct = body.chosen_option == row.correct_option
    session.add(
        PracticeAttempt(
            practice_question_id=row.id,
            user_id=user.id,
            chosen_option=body.chosen_option,
            correct=correct,
        )
    )
    return PracticeAttemptOut(
        correct=correct, correct_option=row.correct_option, explanation=row.explanation
    )


@router.post("/feedback", status_code=201)
def send_feedback(
    body: FeedbackIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict[str, str]:
    """Report a wrong key answer, explanation or practice question."""
    owned_question(session, user, body.question_id)
    session.add(
        Feedback(user_id=user.id, question_id=body.question_id, kind=body.kind, note=body.note)
    )
    return {"status": "recorded"}
