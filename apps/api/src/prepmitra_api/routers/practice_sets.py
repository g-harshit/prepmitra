"""Practice tests on a user's weak subtopics, made from the shared question bank."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from prepmitra_core import practice
from prepmitra_core.models import BankReport, ExamPaper, PracticeSet, PracticeSetItem, User
from prepmitra_core.pipeline.context import PipelineContext
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import current_user, get_context, get_session, owned_mock
from ..schemas import (
    ExplanationOut,
    PracticeAnswersIn,
    PracticeItemOut,
    PracticePlanRow,
    PracticeReportIn,
    PracticeSetCreate,
    PracticeSetOut,
    PracticeSetSummary,
)

router = APIRouter(tags=["practice tests"])

IN_PROGRESS = (practice.PREPARING, practice.WRITING)


def owned_set(session: Session, user: User, set_id: uuid.UUID) -> PracticeSet:
    """A test that belongs to someone else looks exactly like one that does not exist."""
    practice_set = session.get(PracticeSet, set_id)
    if practice_set is None or practice_set.user_id != user.id:
        raise HTTPException(404, "Practice test not found.")
    return practice_set


def _summary(practice_set: PracticeSet) -> dict:
    paper = practice_set.exam_paper
    return {
        "id": practice_set.id,
        "title": practice_set.title,
        "status": practice_set.status,
        "exam_name": paper.exam_name,
        "paper_name": paper.paper_name,
        "mock_id": practice_set.mock_id,
        "size": practice_set.size,
        "questions": len(practice_set.items),
        "plan": [PracticePlanRow(**row) for row in practice_set.plan],
        "notes": list(practice_set.notes or []),
        "failure_reason": practice_set.failure_reason,
        "correct": practice_set.correct,
        "wrong": practice_set.wrong,
        "skipped": practice_set.skipped,
        "score": practice_set.score,
        "max_score": practice_set.max_score,
        "created_at": practice_set.created_at,
        "finished_at": practice_set.finished_at,
    }


def _full(session: Session, user: User, practice_set: PracticeSet) -> PracticeSetOut:
    finished = practice_set.status == practice.FINISHED
    # A test that is still being written shows no questions: more are on the way.
    visible = practice_set.status in (practice.READY, practice.FINISHED)
    names = {row["subtopic_slug"]: (row["topic"], row["subtopic"]) for row in practice_set.plan}
    reported = set(
        session.scalars(
            select(BankReport.bank_question_id).where(
                BankReport.user_id == user.id,
                BankReport.bank_question_id.in_(
                    [item.bank_question_id for item in practice_set.items]
                ),
            )
        )
        if finished
        else []
    )
    items = []
    for item in practice_set.items if visible else []:
        question = item.bank_question
        topic, subtopic = names.get(question.subtopic_slug, ("", ""))
        body = question.explanation or {}
        items.append(
            PracticeItemOut(
                id=item.id,
                position=item.position,
                topic=topic,
                subtopic=subtopic,
                text=question.text,
                options=question.options,
                chosen_option=item.chosen_option,
                correct_option=question.correct_option if finished else None,
                explanation=(
                    ExplanationOut(
                        language="english",
                        correct_option=question.correct_option,
                        summary=body.get("summary", ""),
                        options=body.get("options", []),
                    )
                    if finished
                    else None
                ),
                reported=question.id in reported,
            )
        )
    return PracticeSetOut(**_summary(practice_set), items=items)


@router.post("/practice-sets", response_model=PracticeSetOut, status_code=201)
def create_practice_set(
    body: PracticeSetCreate,
    ctx: PipelineContext = Depends(get_context),
    user: User = Depends(current_user),
) -> PracticeSetOut:
    """Make a practice test. It is ready at once when the question bank has enough
    questions. Otherwise the worker writes the missing ones and the test follows."""
    session = ctx.session
    waiting = session.scalar(
        select(PracticeSet.id).where(
            PracticeSet.user_id == user.id, PracticeSet.status.in_(IN_PROGRESS)
        )
    )
    if waiting is not None:
        raise HTTPException(409, "Your last practice test is still being prepared. Open that one.")
    mock = owned_mock(session, user, body.mock_id) if body.mock_id else None
    if mock is not None and mock.status != "report_ready":
        raise HTTPException(409, "A practice test can be made once this mock's report is ready.")
    paper = mock.exam_paper if mock else None
    if paper is None and body.exam_paper_id is not None:
        paper = session.get(ExamPaper, body.exam_paper_id)
    if paper is None:
        raise HTTPException(422, "Say which mock or which exam the practice test is for.")
    try:
        if body.subtopics:
            plan = practice.plan_from_subtopics(session, paper, body.subtopics, body.size, mock)
        elif mock is not None:
            plan = practice.plan_from_mock(mock, body.size)
        else:
            raise practice.PracticeError("Pick at least one topic to practise.")
    except practice.PracticeError as exc:
        raise HTTPException(409, str(exc)) from exc

    names = [row["subtopic"] for row in plan]
    title = ", ".join(names[:2]) + (f" and {len(names) - 2} more" if len(names) > 2 else "")
    practice_set = PracticeSet(
        user_id=user.id,
        exam_paper_id=paper.id,
        mock_id=mock.id if mock else None,
        title=title[:200],
        size=body.size,
        plan=plan,
        notes=[],
    )
    session.add(practice_set)
    gaps = practice.fill_set(session, practice_set)
    if not gaps or ctx.ai is None:
        practice.settle(practice_set, gaps, ai_on=False)
    if practice_set.status == practice.FAILED:
        reason = practice_set.failure_reason
        session.delete(practice_set)
        raise HTTPException(409, reason)
    return _full(session, user, practice_set)


@router.get("/practice-sets", response_model=list[PracticeSetSummary])
def list_practice_sets(
    mock_id: uuid.UUID | None = None,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> list[PracticeSetSummary]:
    query = select(PracticeSet).where(PracticeSet.user_id == user.id)
    if mock_id is not None:
        query = query.where(PracticeSet.mock_id == mock_id)
    rows = session.scalars(query.order_by(PracticeSet.created_at.desc()).limit(100)).all()
    return [PracticeSetSummary(**_summary(row)) for row in rows]


@router.get("/practice-sets/{set_id}", response_model=PracticeSetOut)
def read_practice_set(
    set_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> PracticeSetOut:
    return _full(session, user, owned_set(session, user, set_id))


@router.put("/practice-sets/{set_id}/answers", response_model=PracticeSetOut)
def save_answers(
    set_id: uuid.UUID,
    body: PracticeAnswersIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> PracticeSetOut:
    """Save the answers chosen so far. Answers cannot change once the test is finished."""
    practice_set = owned_set(session, user, set_id)
    if practice_set.status != practice.READY:
        raise HTTPException(409, "Answers can be changed only while the test is open.")
    items = {item.id: item for item in practice_set.items}
    for answer in body.answers:
        item = items.get(answer.item_id)
        if item is None:
            raise HTTPException(404, "A question in this request does not belong to the test.")
        item.chosen_option = answer.chosen_option
    return _full(session, user, practice_set)


@router.post("/practice-sets/{set_id}/finish", response_model=PracticeSetOut)
def finish_practice_set(
    set_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> PracticeSetOut:
    """Score the test and show the answers and explanations."""
    practice_set = owned_set(session, user, set_id)
    if practice_set.status == practice.READY:
        practice.finish_set(session, practice_set)
    elif practice_set.status != practice.FINISHED:
        raise HTTPException(409, "This test is not ready to be finished.")
    return _full(session, user, practice_set)


@router.post("/practice-sets/{set_id}/items/{item_id}/report", status_code=201)
def report_item(
    set_id: uuid.UUID,
    item_id: uuid.UUID,
    body: PracticeReportIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict[str, str]:
    """Say that a question or its answer is wrong. It is then kept out of new tests."""
    practice_set = owned_set(session, user, set_id)
    if practice_set.status != practice.FINISHED:
        raise HTTPException(409, "A question can be reported once the test is finished.")
    item = session.get(PracticeSetItem, item_id)
    if item is None or item.practice_set_id != practice_set.id:
        raise HTTPException(404, "Question not found.")
    practice.report_question(session, user, item.bank_question, body.note)
    return {"status": "recorded"}


@router.delete("/practice-sets/{set_id}", status_code=204)
def delete_practice_set(
    set_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> Response:
    session.delete(owned_set(session, user, set_id))
    return Response(status_code=204)
