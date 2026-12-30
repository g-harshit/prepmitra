"""Actions shared by the API and the worker."""

from __future__ import annotations

from prepmitra_ai import AIError, AIResult
from prepmitra_ai import Explanation as ExplanationBody
from sqlalchemy import update
from sqlalchemy.orm import Session

from .models import Explanation, Mock, PracticeQuestion, PracticeSet, Question
from .pipeline.context import PipelineContext, paper_language, question_input
from .storage import Storage, mock_prefix

PRACTICE_COUNT = 3
LANGUAGE_NAMES = {"en": "English", "hi": "Hindi"}


def store_explanation(
    ctx: PipelineContext,
    mock: Mock,
    question: Question,
    language: str,
    correct_option: str,
    result: AIResult[ExplanationBody],
) -> Explanation:
    """Save an explanation the AI wrote, in place of any older one in that language."""
    for existing in question.explanations:
        if existing.language == language:
            ctx.session.delete(existing)
            ctx.session.flush()
    ctx.log_usage(mock.id, result.usage)
    explanation = Explanation(
        question_id=question.id,
        language=language,
        correct_option=correct_option,
        body=result.data.model_dump(),
        prompt_version=result.usage.prompt_version,
    )
    ctx.session.add(explanation)
    ctx.session.flush()
    return explanation


def ensure_explanation(
    ctx: PipelineContext, mock: Mock, question: Question, language: str
) -> Explanation:
    """Return the stored explanation, writing it first if it does not exist.

    An explanation is tied to the correct option it explains, so changing the
    key produces a fresh explanation.
    """
    key = question.key_entry
    if key is None or key.correct_option is None:
        raise AIError("This question has no answer in the key yet, so it cannot be explained.")
    for existing in question.explanations:
        if existing.language == language and existing.correct_option == key.correct_option:
            return existing
    if ctx.ai is None:
        raise AIError("Explanations need AI, which is switched off.")
    result = ctx.ai.explain(
        mock.exam_paper.exam_name,
        question_input(question),
        key.correct_option,
        language,  # type: ignore[arg-type]
    )
    return store_explanation(ctx, mock, question, language, key.correct_option, result)


def generate_practice(
    ctx: PipelineContext, mock: Mock, question: Question
) -> list[PracticeQuestion]:
    """Return related practice questions, writing them on the first request."""
    if question.practice_questions:
        return list(question.practice_questions)
    key = question.key_entry
    if key is None or key.correct_option is None:
        raise AIError("This question has no answer in the key yet.")
    if ctx.ai is None:
        raise AIError("Practice questions need AI, which is switched off.")
    result = ctx.ai.practice_questions(
        mock.exam_paper.exam_name,
        question_input(question),
        key.correct_option,
        LANGUAGE_NAMES[paper_language(question)],
        PRACTICE_COUNT,
    )
    ctx.log_usage(mock.id, result.usage)
    rows = []
    for item in result.data:
        row = PracticeQuestion(
            parent_question_id=question.id,
            concept=item.concept[:300],
            text=item.text,
            options={option.key: option.text for option in item.options},
            correct_option=item.correct,
            explanation=item.explanation,
            prompt_version=result.usage.prompt_version,
        )
        ctx.session.add(row)
        rows.append(row)
    ctx.session.flush()
    return rows


def delete_mock(session: Session, storage: Storage, mock: Mock) -> None:
    """Remove a mock's stored files and every database row that belongs to it."""
    storage.delete_prefix(mock_prefix(mock.user_id, mock.id))
    # Practice tests made from the mock are the user's own work and stay.
    session.execute(update(PracticeSet).where(PracticeSet.mock_id == mock.id).values(mock_id=None))
    session.delete(mock)
    session.flush()
