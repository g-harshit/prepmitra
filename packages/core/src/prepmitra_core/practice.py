"""The shared question bank and the practice tests made from it.

A practice test is a short set of questions on the subtopics where a user lost the
most marks, at a level that fits how they did there. The questions come from one
bank shared by every user. When the bank has too few for a test, the worker has the
AI write more, has it solve each one independently, and stores only the ones where
the two answers agree. So the bank fills as it is used, and a question is paid for
once however many people later answer it.
"""

from __future__ import annotations

import hashlib
import logging
import random
import re
import uuid
from collections import defaultdict
from functools import partial
from typing import Any

from prepmitra_ai import AIError, BankDraft, QuestionInput, TagChoice
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .models import (
    BankQuestion,
    BankReport,
    ExamPaper,
    Mock,
    PracticeSet,
    PracticeSetItem,
    QuestionType,
    Topic,
    User,
    utcnow,
)
from .pipeline.context import PipelineContext, ask_together, chunks
from .reports import marking_scheme, result_for
from .scoring import MarkingScheme, QuestionResult, Tally, tally

log = logging.getLogger("prepmitra.practice")

LEVELS = ("easy", "medium", "hard")
OPTION_KEYS = ("a", "b", "c", "d")

DEFAULT_SIZE = 15
MIN_SIZE, MAX_SIZE = 5, 30
# A test covers at most this many subtopics, with at least this many questions on each.
MAX_SUBTOPICS = 4
MIN_PER_SUBTOPIC = 3
# A test with fewer questions than this is not worth serving.
MIN_USABLE = 5

# Questions asked for in one write request, and extra ones written for each gap
# because some will fail their check.
WRITE_BATCH = 6
SPARE = 2
CHECK_BATCH = 10
# How many times new questions are written for one test before it goes out short.
WRITE_ROUNDS = 2
# How many times the worker tries to prepare a test before giving up.
MAX_ATTEMPTS = 3
# After this many answers a question's level comes from how people did on it.
CALIBRATE_AFTER = 20
# A question is taken out of use once this many different users report it.
REPORTS_TO_HOLD = 1

PREPARING, WRITING, READY, FINISHED, FAILED = "preparing", "writing", "ready", "finished", "failed"
ACTIVE, HELD = "active", "held"


class PracticeError(ValueError):
    """A practice test cannot be made as asked. The text is shown to the user."""


# ---------- levels ----------


def level_for(accuracy: float | None) -> str:
    """The level to practise at, from how the user did on a subtopic."""
    if accuracy is None or accuracy < 0.4:
        return "easy"
    return "medium" if accuracy < 0.7 else "hard"


def effective_difficulty(question: BankQuestion) -> str:
    """A question's level: as written at first, then from how people answer it."""
    if question.times_answered < CALIBRATE_AFTER:
        return question.difficulty
    rate = question.times_correct / question.times_answered
    if rate > 0.7:
        return "easy"
    return "hard" if rate < 0.4 else "medium"


# ---------- planning ----------


def share(size: int, weights: list[float], minimum: int) -> list[int]:
    """Split ``size`` questions between groups in proportion to their weights,
    giving every group at least ``minimum``."""
    count = len(weights)
    spare = size - minimum * count
    total = sum(weights) or 1.0
    exact = [spare * weight / total for weight in weights]
    parts = [int(value) for value in exact]
    # Hand the questions lost to rounding to the groups that lost the most.
    by_remainder = sorted(range(count), key=lambda i: exact[i] - parts[i], reverse=True)
    for i in by_remainder[: spare - sum(parts)]:
        parts[i] += 1
    return [minimum + part for part in parts]


def _plan_row(subtopic: Topic, count: int, level: str) -> dict[str, Any]:
    parent = subtopic.parent
    return {
        "subtopic_slug": subtopic.slug,
        "topic_slug": parent.slug if parent else subtopic.slug,
        "subtopic": subtopic.name,
        "topic": parent.name if parent else subtopic.name,
        "count": count,
        "level": level,
    }


def _subtopic_tallies(mock: Mock) -> list[tuple[Topic, Tally]]:
    """How the user did on each subtopic of a mock."""
    scheme = marking_scheme(mock)
    groups: dict[uuid.UUID, list[QuestionResult]] = defaultdict(list)
    rows: dict[uuid.UUID, Topic] = {}
    for question in mock.questions:
        if question.excluded or question.topic is None:
            continue
        groups[question.topic.id].append(result_for(question))
        rows[question.topic.id] = question.topic
    return [(rows[key], tally(results, scheme)) for key, results in groups.items()]


def plan_from_mock(mock: Mock, size: int) -> list[dict[str, Any]]:
    """Plan a test on the subtopics where this mock's marks were missed."""
    tallies = _subtopic_tallies(mock)
    if not tallies:
        raise PracticeError(
            "This mock has no topic analysis yet, so its weak topics are not known. "
            "Run the analysis first, or pick the topics yourself."
        )
    missed = [(topic, t, t.max_score - t.score) for topic, t in tallies if t.wrong or t.skipped]
    if not missed:
        raise PracticeError(
            "You got every question in this mock right, so there is no weak topic to practise."
        )
    missed.sort(key=lambda row: (-row[2], -row[1].wrong, row[0].name))
    weakest = missed[: min(MAX_SUBTOPICS, max(1, size // MIN_PER_SUBTOPIC))]
    counts = share(size, [row[2] for row in weakest], MIN_PER_SUBTOPIC)
    return [
        _plan_row(topic, count, level_for(t.accuracy))
        for (topic, t, _), count in zip(weakest, counts, strict=True)
    ]


def plan_from_subtopics(
    session: Session, paper: ExamPaper, slugs: list[str], size: int, mock: Mock | None
) -> list[dict[str, Any]]:
    """Plan a test on subtopics the user picked."""
    wanted = list(dict.fromkeys(slugs))[: max(1, size // MIN_PER_SUBTOPIC)]
    found = session.scalars(
        select(Topic).where(
            Topic.exam_paper_id == paper.id, Topic.slug.in_(wanted), Topic.parent_id.is_not(None)
        )
    ).all()
    by_slug = {topic.slug: topic for topic in found}
    topics = [by_slug[slug] for slug in wanted if slug in by_slug]
    if not topics:
        raise PracticeError("None of these topics belong to this exam.")
    accuracy = {topic.id: t.accuracy for topic, t in _subtopic_tallies(mock)} if mock else {}
    counts = share(size, [1.0] * len(topics), MIN_PER_SUBTOPIC)
    return [
        _plan_row(topic, count, level_for(accuracy[topic.id]) if topic.id in accuracy else "medium")
        for topic, count in zip(topics, counts, strict=True)
    ]


# ---------- choosing questions ----------


def _served_to(session: Session, user_id: uuid.UUID) -> set[uuid.UUID]:
    """Bank questions this user has already been given, in any test."""
    return set(
        session.scalars(
            select(PracticeSetItem.bank_question_id)
            .join(PracticeSet, PracticeSet.id == PracticeSetItem.practice_set_id)
            .where(PracticeSet.user_id == user_id)
        )
    )


def fill_set(session: Session, practice_set: PracticeSet) -> list[dict[str, Any]]:
    """Attach bank questions to a test as its plan asks. Returns the gaps: plan rows
    that are still short, each with the number ``missing``."""
    session.flush()
    seen = _served_to(session, practice_set.user_id)
    have: dict[str, int] = defaultdict(int)
    for item in practice_set.items:
        have[item.bank_question.subtopic_slug] += 1
    position = max((item.position for item in practice_set.items), default=0)
    shuffle = random.Random(str(practice_set.id))
    gaps: list[dict[str, Any]] = []
    for row in practice_set.plan:
        need = row["count"] - have[row["subtopic_slug"]]
        if need <= 0:
            continue
        candidates = [
            question
            for question in session.scalars(
                select(BankQuestion)
                .where(
                    BankQuestion.subtopic_slug == row["subtopic_slug"],
                    BankQuestion.status == ACTIVE,
                )
                .order_by(BankQuestion.created_at)
                .limit(400)
            )
            if question.id not in seen
        ]
        shuffle.shuffle(candidates)
        wanted_level = LEVELS.index(row["level"])
        # Nearest level first, and among those the ones written for this exam.
        candidates.sort(
            key=lambda q: (
                abs(LEVELS.index(effective_difficulty(q)) - wanted_level),
                q.exam_slug != practice_set.exam_paper.slug,
            )
        )
        for question in candidates[:need]:
            position += 1
            practice_set.items.append(
                PracticeSetItem(position=position, bank_question=question, chosen_option=None)
            )
            seen.add(question.id)
        if len(candidates) < need:
            gaps.append({**row, "missing": need - len(candidates)})
    session.flush()
    return gaps


# ---------- writing and checking new questions ----------


def fingerprint(text: str) -> str:
    """The same for two wordings that differ only in case, spacing or punctuation."""
    return hashlib.sha256(re.sub(r"[^a-z0-9]+", " ", text.lower()).strip().encode()).hexdigest()


def _usable(draft: BankDraft) -> bool:
    """Four different, non-empty options a to d and a question of some length."""
    options = {option.key: option.text.strip() for option in draft.options}
    return (
        len(draft.text.strip()) >= 15
        and len(draft.options) == 4
        and set(options) == set(OPTION_KEYS)
        and all(options.values())
        and len({text.lower() for text in options.values()}) == 4
    )


def write_questions(
    ctx: PipelineContext,
    paper: ExamPaper,
    gaps: list[dict[str, Any]],
    mock_id: uuid.UUID | None = None,
) -> tuple[int, int]:
    """Have the AI write questions for the gaps, check each one and store them.

    Every new question is solved again by a separate request that is not told the
    intended answer. Where the two agree the question becomes active. Where they do
    not, or the check did not come back, it is stored as held and never served.
    Returns how many were stored as active and as held.
    """
    assert ctx.ai is not None
    session = ctx.session
    workers = ctx.settings.ai_parallel_calls
    types = [
        TagChoice(slug=t.slug, name=t.name, description=t.description)
        for t in session.scalars(
            select(QuestionType)
            .where(QuestionType.exam_paper_id == paper.id)
            .order_by(QuestionType.position)
        )
    ]
    requests: list[tuple[dict[str, Any], int]] = []
    calls = []
    for gap in gaps:
        written = list(
            session.scalars(
                select(BankQuestion.text)
                .where(BankQuestion.subtopic_slug == gap["subtopic_slug"])
                .order_by(BankQuestion.created_at.desc())
                .limit(40)
            )
        )
        wanted = gap["missing"] + SPARE
        for size in [WRITE_BATCH] * (wanted // WRITE_BATCH) + [wanted % WRITE_BATCH]:
            if size == 0:
                continue
            requests.append((gap, size))
            calls.append(
                partial(
                    ctx.ai.write_questions,
                    paper.exam_name,
                    gap["topic"],
                    gap["subtopic"],
                    gap["level"],
                    types,
                    size,
                    written,
                )
            )

    drafts: list[tuple[dict[str, Any], BankDraft, str]] = []
    prints: set[str] = set()
    version = ""
    for position, result in ask_together(calls, workers):
        gap = requests[position][0]
        if isinstance(result, AIError):
            log.warning("Writing questions on %s failed: %s", gap["subtopic_slug"], result)
            continue
        ctx.log_usage(mock_id, result.usage)
        version = result.usage.prompt_version
        for draft in result.data:
            print_ = fingerprint(draft.text)
            if _usable(draft) and print_ not in prints:
                prints.add(print_)
                drafts.append((gap, draft, print_))
    if not drafts:
        return 0, 0
    known = set(
        session.scalars(
            select(BankQuestion.fingerprint).where(BankQuestion.fingerprint.in_(prints))
        )
    )
    drafts = [row for row in drafts if row[2] not in known]

    # The check: solve each question without being told the intended answer.
    numbered = list(enumerate(drafts, start=1))
    checks = [
        partial(
            ctx.ai.answer_questions,
            paper.exam_name,
            [
                QuestionInput(
                    number=number,
                    text=draft.text,
                    options={option.key: option.text for option in draft.options},
                )
                for number, (_, draft, _) in batch
            ],
        )
        for batch in chunks(numbered, CHECK_BATCH)
    ]
    solved: dict[int, tuple[str, str]] = {}
    for _, result in ask_together(checks, workers):
        if isinstance(result, AIError):
            log.warning("Checking new questions failed: %s", result)
            continue
        ctx.log_usage(mock_id, result.usage)
        solved.update({answer.number: (answer.correct, answer.reason) for answer in result.data})

    active = held = 0
    type_slugs = {t.slug for t in types}
    for number, (gap, draft, print_) in numbered:
        answer = solved.get(number)
        agreed = answer is not None and answer[0] == draft.correct
        if agreed:
            active += 1
            held_reason = None
        else:
            held += 1
            held_reason = (
                f"The check answered ({answer[0]}), not ({draft.correct}): {answer[1]}"
                if answer
                else "The check did not come back, so this question was never verified."
            )
        session.add(
            BankQuestion(
                topic_slug=gap["topic_slug"],
                subtopic_slug=gap["subtopic_slug"],
                exam_slug=paper.slug,
                question_type=draft.question_type if draft.question_type in type_slugs else "",
                difficulty=gap["level"],
                text=draft.text.strip(),
                options={option.key: option.text.strip() for option in draft.options},
                correct_option=draft.correct,
                explanation=draft.explanation.model_dump(),
                status=ACTIVE if agreed else HELD,
                held_reason=held_reason,
                fingerprint=print_,
                prompt_version=version,
            )
        )
    session.flush()
    log.info("Question bank: %d new questions passed their check, %d were held.", active, held)
    return active, held


# ---------- preparing a test ----------

SHORT_NOTE = (
    "Only {got} questions could be prepared for these topics, so this test is shorter than planned."
)
NO_AI = (
    "There are not enough questions on these topics yet, and AI is switched off, "
    "so no new ones can be written."
)
NOT_ENOUGH = "Not enough new questions passed their check this time. Try again."
GAVE_UP = "This practice test could not be prepared. Try again."


def settle(practice_set: PracticeSet, gaps: list[dict[str, Any]], ai_on: bool) -> None:
    """Decide whether a test is ready to take with the questions it has."""
    got = len(practice_set.items)
    if not gaps or got >= MIN_USABLE:
        practice_set.status = READY
        if gaps:
            practice_set.notes = [*practice_set.notes, SHORT_NOTE.format(got=got)]
        return
    practice_set.status = FAILED
    practice_set.failure_reason = NOT_ENOUGH if ai_on else NO_AI


def prepare_set(ctx: PipelineContext, practice_set: PracticeSet) -> None:
    """The worker's part: write what the bank lacks, then finish filling the test."""
    gaps = fill_set(ctx.session, practice_set)
    # A second round covers the questions that failed their check in the first.
    for _ in range(WRITE_ROUNDS):
        if not gaps or ctx.ai is None:
            break
        write_questions(ctx, practice_set.exam_paper, gaps, practice_set.mock_id)
        gaps = fill_set(ctx.session, practice_set)
    settle(practice_set, gaps, ai_on=ctx.ai is not None)


def claim_preparing(session: Session) -> PracticeSet | None:
    """Take the oldest test that is waiting for the worker and mark it as being written."""
    while True:
        # Only the id is selected: the row lock cannot be taken on a joined query.
        set_id = session.scalar(
            select(PracticeSet.id)
            .where(PracticeSet.status == PREPARING)
            .order_by(PracticeSet.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if set_id is None:
            session.rollback()
            return None
        practice_set = session.get(PracticeSet, set_id)
        assert practice_set is not None
        practice_set.attempts += 1
        if practice_set.attempts > MAX_ATTEMPTS:
            practice_set.status = FAILED
            practice_set.failure_reason = GAVE_UP
            session.commit()
            continue
        practice_set.status = WRITING
        session.commit()
        return practice_set


def requeue_interrupted(session: Session) -> int:
    """Tests a worker was writing when it stopped go back to waiting."""
    result = session.execute(
        update(PracticeSet).where(PracticeSet.status == WRITING).values(status=PREPARING)
    )
    return result.rowcount or 0


# ---------- taking a test ----------


def finish_set(session: Session, practice_set: PracticeSet) -> None:
    """Score a test with its exam's marking and record how each question was answered."""
    paper = practice_set.exam_paper
    scheme = MarkingScheme(
        marks_per_question=paper.marks_per_question,
        negative_numerator=paper.negative_numerator,
        negative_denominator=paper.negative_denominator,
    )
    results = [
        QuestionResult(
            number=item.position,
            chosen=item.chosen_option,
            correct=item.bank_question.correct_option,
        )
        for item in practice_set.items
    ]
    total = tally(results, scheme)
    practice_set.correct = total.correct
    practice_set.wrong = total.wrong
    practice_set.skipped = total.skipped
    practice_set.score = total.score
    practice_set.max_score = total.max_score
    practice_set.status = FINISHED
    practice_set.finished_at = utcnow()
    answered = [item for item in practice_set.items if item.chosen_option]
    right = [i for i in answered if i.chosen_option == i.bank_question.correct_option]
    # Counted in the database, so two people finishing at once do not lose a count.
    if answered:
        session.execute(
            update(BankQuestion)
            .where(BankQuestion.id.in_([item.bank_question_id for item in answered]))
            .values(times_answered=BankQuestion.times_answered + 1)
        )
    if right:
        session.execute(
            update(BankQuestion)
            .where(BankQuestion.id.in_([item.bank_question_id for item in right]))
            .values(times_correct=BankQuestion.times_correct + 1)
        )


def report_question(session: Session, user: User, question: BankQuestion, note: str) -> bool:
    """Record that a user says a question is wrong. Returns True when it is now held."""
    already = session.scalar(
        select(BankReport.id).where(
            BankReport.bank_question_id == question.id, BankReport.user_id == user.id
        )
    )
    if already is None:
        session.add(BankReport(bank_question_id=question.id, user_id=user.id, note=note[:2000]))
        session.flush()
    reports = session.scalar(
        select(func.count())
        .select_from(BankReport)
        .where(BankReport.bank_question_id == question.id)
    )
    if (reports or 0) >= REPORTS_TO_HOLD and question.status == ACTIVE:
        question.status = HELD
        question.held_reason = (
            f"Reported by a user: {note[:500]}" if note else "Reported by a user."
        )
    return question.status == HELD
