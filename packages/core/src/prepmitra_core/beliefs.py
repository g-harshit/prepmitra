"""The list of things a user believes wrongly, worked out from their mock answers.

Most questions in these exams test several statements at once, and the option a
candidate picks shows what they think of each one. Choosing "1 and 3 only" when the
answer is "1 only" means taking statement 3 as true. A report that says "one wrong in
Polity" throws that away. This keeps it: every wrongly answered question is broken
into its statements, and the ones the user took the wrong way, or whose answer did
not show what they think, become quick true-or-false checks that come back until
they are answered right twice.

Each statement's truth is judged a second time by a request that sees the statement
alone. Where the two verdicts differ the statement is held and never shown, because
a wrong "fact" here would teach the mistake it is meant to fix.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta
from functools import partial

from prepmitra_ai import AIError, AnsweredQuestion, BeliefDraft
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import jobs
from .models import Belief, Job, Mock, Question, utcnow
from .pipeline.context import PipelineContext, ask_together, chunks, question_input
from .practice import fingerprint

log = logging.getLogger("prepmitra.beliefs")

ACTIVE, HELD = "active", "held"
FIND_BATCH = 5
JUDGE_BATCH = 20
MAX_PER_QUESTION = 6
# A statement is cleared once it has been answered right this many times in a row.
RIGHT_IN_A_ROW = 2
AGAIN_AFTER_RIGHT = timedelta(days=3)
AGAIN_AFTER_WRONG = timedelta(days=1)


def wrongly_held(draft: BeliefDraft) -> bool:
    return (draft.shown == "believed_true" and not draft.is_true) or (
        draft.shown == "believed_false" and draft.is_true
    )


def questions_to_study(mock: Mock) -> dict[uuid.UUID, tuple[Question, str, str]]:
    """Questions answered wrongly, or rightly by a guess: each with the option chosen
    and the correct one."""
    found = {}
    for question in mock.questions:
        response, key = question.response, question.key_entry
        if question.excluded or response is None or key is None or key.correct_option is None:
            continue
        if response.status != "answered" or response.chosen_option is None:
            continue
        if response.chosen_option != key.correct_option or response.guessed:
            found[question.id] = (question, response.chosen_option, key.correct_option)
    return found


def build_for_mock(ctx: PipelineContext, mock: Mock) -> tuple[int, int]:
    """Bring a mock's statements up to date with its answers and key.

    Safe to run again: questions already done are left alone, and statements whose
    answer or key has changed since are removed and worked out afresh. Returns how
    many statements were added as active and as held.
    """
    assert ctx.ai is not None
    session = ctx.session
    wanted = questions_to_study(mock)
    done: set[uuid.UUID] = set()
    for belief in session.scalars(select(Belief).where(Belief.mock_id == mock.id)).all():
        current = wanted.get(belief.question_id)
        if current is None or current[1:] != (belief.chosen_option, belief.correct_option):
            session.delete(belief)
        else:
            done.add(belief.question_id)
    session.flush()
    todo = [row for question_id, row in wanted.items() if question_id not in done]
    if not todo:
        return 0, 0

    exam = mock.exam_paper.exam_name
    workers = ctx.settings.ai_parallel_calls
    batches = chunks(todo, FIND_BATCH)
    calls = [
        partial(
            ctx.ai.find_beliefs,
            exam,
            [
                AnsweredQuestion(question=question_input(q), correct=correct, chosen=chosen)
                for q, chosen, correct in batch
            ],
        )
        for batch in batches
    ]
    drafts: list[tuple[Question, str, str, int, BeliefDraft]] = []
    version = ""
    for position, result in ask_together(calls, workers):
        if isinstance(result, AIError):
            log.warning("Finding beliefs for mock %s failed: %s", mock.id, result)
            continue
        ctx.log_usage(mock.id, result.usage)
        version = result.usage.prompt_version
        by_number = {q.number: (q, chosen, correct) for q, chosen, correct in batches[position]}
        for item in result.data:
            if item.number not in by_number:
                continue
            question, chosen, correct = by_number[item.number]
            seen: set[str] = set()
            for draft in item.beliefs[:MAX_PER_QUESTION]:
                print_ = fingerprint(draft.statement)
                # Statements the answer shows were taken the right way need no work.
                useful = draft.shown == "unknown" or wrongly_held(draft)
                if useful and len(draft.statement.strip()) >= 12 and print_ not in seen:
                    seen.add(print_)
                    drafts.append((question, chosen, correct, len(seen), draft))
    if not drafts:
        return 0, 0

    # The check: is each statement true, judged with nothing else to go on.
    numbered = list(enumerate(drafts, start=1))
    checks = [
        partial(
            ctx.ai.judge_statements,
            exam,
            [(number, row[4].statement) for number, row in batch],
        )
        for batch in chunks(numbered, JUDGE_BATCH)
    ]
    verdicts: dict[int, tuple[bool, str]] = {}
    for _, result in ask_together(checks, workers):
        if isinstance(result, AIError):
            log.warning("Checking statements for mock %s failed: %s", mock.id, result)
            continue
        ctx.log_usage(mock.id, result.usage)
        verdicts.update({v.number: (v.is_true, v.reason) for v in result.data})

    active = held = 0
    for number, (question, chosen, correct, position, draft) in numbered:
        verdict = verdicts.get(number)
        agreed = verdict is not None and verdict[0] == draft.is_true
        if agreed:
            active += 1
            held_reason = None
        else:
            held += 1
            held_reason = (
                f"The check judged it {'true' if verdict[0] else 'false'}: {verdict[1]}"
                if verdict
                else "The check did not come back, so this statement was never verified."
            )
        session.add(
            Belief(
                user_id=mock.user_id,
                mock_id=mock.id,
                question_id=question.id,
                chosen_option=chosen,
                correct_option=correct,
                position=position,
                statement=draft.statement.strip(),
                is_true=draft.is_true,
                correction=draft.correction.strip(),
                shown=draft.shown,
                status=ACTIVE if agreed else HELD,
                held_reason=held_reason,
                prompt_version=version,
            )
        )
    session.flush()
    log.info("Beliefs for mock %s: %d statements kept, %d held.", mock.id, active, held)
    return active, held


def state_for_mock(session: Session, mock_id: uuid.UUID) -> tuple[bool, bool]:
    """Whether a mock's statements are being worked out now, and whether they ever were."""
    statuses = set(
        session.scalars(select(Job.status).where(Job.mock_id == mock_id, Job.kind == jobs.BELIEFS))
    )
    return bool(statuses & {jobs.QUEUED, jobs.RUNNING}), jobs.DONE in statuses


def refresh_later(session: Session, mock: Mock, delay_seconds: float = 20) -> None:
    """After an answer or the key changes: redo the statements, if this mock has any."""
    if any(state_for_mock(session, mock.id)):
        jobs.enqueue(session, mock.id, jobs.BELIEFS, delay_seconds=delay_seconds)


# ---------- the true-or-false check ----------


def is_due(belief: Belief, now: datetime) -> bool:
    due = belief.due_at
    if due.tzinfo is None:  # SQLite hands times back without a zone
        due = due.replace(tzinfo=now.tzinfo)
    return belief.status == ACTIVE and not belief.cleared and due <= now


def record_check(belief: Belief, answer: bool, now: datetime | None = None) -> bool:
    """Record one true-or-false answer. Returns whether it was right."""
    now = now or utcnow()
    right = answer == belief.is_true
    belief.times_checked += 1
    belief.last_checked_at = now
    if right:
        belief.streak += 1
        belief.cleared = belief.streak >= RIGHT_IN_A_ROW
        belief.due_at = now + AGAIN_AFTER_RIGHT
    else:
        belief.streak = 0
        belief.cleared = False
        belief.due_at = now + AGAIN_AFTER_WRONG
    return right
