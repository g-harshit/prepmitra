"""What the user believes wrongly, from their mock answers, and the checks that fix it."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from prepmitra_ai import AIProvider
from prepmitra_core import beliefs, jobs
from prepmitra_core.models import Belief, Mock, User, utcnow
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..deps import current_user, get_ai, get_session, owned_mock
from ..schemas import (
    BeliefCard,
    BeliefCheckIn,
    BeliefCheckOut,
    BeliefCounts,
    BeliefLedger,
    BeliefOut,
)

router = APIRouter(tags=["beliefs"])


def _active(session: Session, user: User, mock_id: uuid.UUID | None = None) -> list[Belief]:
    query = (
        select(Belief)
        .where(Belief.user_id == user.id, Belief.status == beliefs.ACTIVE)
        .options(joinedload(Belief.question))
        .order_by(Belief.created_at, Belief.position)
    )
    if mock_id is not None:
        query = query.where(Belief.mock_id == mock_id)
    return list(session.scalars(query).unique())


def _topics(belief: Belief) -> tuple[str | None, str | None]:
    subtopic = belief.question.topic
    if subtopic is None:
        return None, None
    return (subtopic.parent.name if subtopic.parent else subtopic.name), subtopic.name


@router.get("/beliefs", response_model=BeliefLedger)
def read_beliefs(
    mock_id: uuid.UUID | None = None,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> BeliefLedger:
    """Every statement the user has to get right, for one mock or all of them."""
    building = built = False
    if mock_id is not None:
        owned_mock(session, user, mock_id)
        building, built = beliefs.state_for_mock(session, mock_id)
    rows = _active(session, user, mock_id)
    titles = dict(
        session.execute(
            select(Mock.id, Mock.title).where(Mock.id.in_({row.mock_id for row in rows}))
        ).all()
    )
    now = utcnow()
    items = []
    for row in rows:
        topic, subtopic = _topics(row)
        # A statement the paper did not settle keeps its answer hidden until the
        # user has been asked it once. Showing it first would waste the check.
        hidden = row.shown == "unknown" and row.times_checked == 0
        items.append(
            BeliefOut(
                id=row.id,
                statement=row.statement,
                topic=topic,
                subtopic=subtopic,
                mock_id=row.mock_id,
                mock_title=titles.get(row.mock_id, ""),
                question_number=row.question.number,
                shown=row.shown,
                is_true=None if hidden else row.is_true,
                correction=None if hidden else row.correction,
                times_checked=row.times_checked,
                streak=row.streak,
                cleared=row.cleared,
                due=beliefs.is_due(row, now),
            )
        )
    counts = BeliefCounts(
        wrong=sum(1 for i in items if i.shown != "unknown" and not i.cleared),
        unchecked=sum(1 for i in items if i.shown == "unknown" and i.times_checked == 0),
        due=sum(1 for i in items if i.due),
        cleared=sum(1 for i in items if i.cleared),
        total=len(items),
    )
    return BeliefLedger(building=building, built=built, counts=counts, items=items)


@router.get("/beliefs/due", response_model=list[BeliefCard])
def due_beliefs(
    limit: int = 20,
    mock_id: uuid.UUID | None = None,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> list[BeliefCard]:
    """Statements to check now, without their answers. Those the paper showed the
    user holds wrongly come first."""
    now = utcnow()
    rows = [row for row in _active(session, user, mock_id) if beliefs.is_due(row, now)]
    rows.sort(key=lambda row: row.shown == "unknown")
    cards = []
    for row in rows[: max(1, min(limit, 50))]:
        topic, subtopic = _topics(row)
        cards.append(BeliefCard(id=row.id, statement=row.statement, topic=topic, subtopic=subtopic))
    return cards


@router.post("/beliefs/{belief_id}/check", response_model=BeliefCheckOut)
def check_belief(
    belief_id: uuid.UUID,
    body: BeliefCheckIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> BeliefCheckOut:
    """Answer true or false. Right twice in a row clears the statement."""
    row = session.get(Belief, belief_id)
    if row is None or row.user_id != user.id or row.status != beliefs.ACTIVE:
        raise HTTPException(404, "Statement not found.")
    right = beliefs.record_check(row, body.answer)
    return BeliefCheckOut(
        right=right,
        is_true=row.is_true,
        correction=row.correction,
        streak=row.streak,
        cleared=row.cleared,
    )


@router.post("/mocks/{mock_id}/beliefs/build", response_model=BeliefLedger, status_code=202)
def build_beliefs(
    mock_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
    ai: AIProvider | None = Depends(get_ai),
) -> BeliefLedger:
    """Work out this mock's statements, for a mock scored before this existed or
    while AI was off."""
    mock = owned_mock(session, user, mock_id)
    if mock.status != "report_ready":
        raise HTTPException(409, "This is available once the report is ready.")
    if ai is None:
        raise HTTPException(409, "AI is switched off, so the statements cannot be worked out.")
    jobs.enqueue(session, mock.id, jobs.BELIEFS)
    return read_beliefs(mock_id, session, user)
