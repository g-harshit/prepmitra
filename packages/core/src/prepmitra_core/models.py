"""Database tables.

Every user-owned row carries the user's ID directly or through its mock.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=utcnow)


# ---------- people ----------


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _pk()
    google_subject: Mapped[str | None] = mapped_column(String(255), unique=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    explanation_language: Mapped[str] = mapped_column(String(16), default="english")
    created_at: Mapped[datetime] = _created()


# ---------- exam settings ----------


class ExamPaper(Base):
    __tablename__ = "exam_papers"

    id: Mapped[uuid.UUID] = _pk()
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    exam_name: Mapped[str] = mapped_column(String(200))
    paper_name: Mapped[str] = mapped_column(String(200))
    question_count: Mapped[int] = mapped_column(Integer)
    marks_per_question: Mapped[float] = mapped_column(Float)
    negative_numerator: Mapped[int] = mapped_column(Integer, default=0)
    negative_denominator: Mapped[int] = mapped_column(Integer, default=1)
    config_version: Mapped[int] = mapped_column(Integer, default=1)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    topics: Mapped[list[Topic]] = relationship(back_populates="exam_paper")
    question_types: Mapped[list[QuestionType]] = relationship(back_populates="exam_paper")


class Topic(Base):
    """One node of the fixed topic tree. Subtopics point to their parent topic."""

    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("exam_paper_id", "slug"),)

    id: Mapped[uuid.UUID] = _pk()
    exam_paper_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exam_papers.id"))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("topics.id"))
    slug: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200))
    position: Mapped[int] = mapped_column(Integer, default=0)

    exam_paper: Mapped[ExamPaper] = relationship(back_populates="topics")
    # A subtopic is always shown with its topic, so the two come in one query.
    parent: Mapped[Topic | None] = relationship(remote_side="Topic.id", lazy="joined", join_depth=1)


class QuestionType(Base):
    __tablename__ = "question_types"
    __table_args__ = (UniqueConstraint("exam_paper_id", "slug"),)

    id: Mapped[uuid.UUID] = _pk()
    exam_paper_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exam_papers.id"))
    slug: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    position: Mapped[int] = mapped_column(Integer, default=0)

    exam_paper: Mapped[ExamPaper] = relationship(back_populates="question_types")


class ExamRequest(Base):
    __tablename__ = "exam_requests"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    exam_name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = _created()


# ---------- mocks ----------


class Mock(Base):
    __tablename__ = "mocks"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    exam_paper_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exam_papers.id"))
    title: Mapped[str] = mapped_column(String(200), default="")
    provider_name: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(32), default="created")
    failure_reason: Mapped[str | None] = mapped_column(Text)
    # Where the answer key came from: uploaded, ai, ai_edited, manual, none.
    key_source: Mapped[str] = mapped_column(String(32), default="none")
    # Where the user's answers came from: response_sheet, tick_marks, manual.
    answers_source: Mapped[str] = mapped_column(String(32), default="manual")
    score: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    exam_paper: Mapped[ExamPaper] = relationship(lazy="joined")
    files: Mapped[list[MockFile]] = relationship(
        back_populates="mock", cascade="all, delete-orphan", lazy="selectin"
    )
    questions: Mapped[list[Question]] = relationship(
        back_populates="mock", cascade="all, delete-orphan", order_by="Question.number"
    )


class MockFile(Base):
    __tablename__ = "mock_files"
    __table_args__ = (UniqueConstraint("mock_id", "kind"),)

    id: Mapped[uuid.UUID] = _pk()
    mock_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mocks.id", ondelete="CASCADE"))
    # paper, answer_key or response_sheet
    kind: Mapped[str] = mapped_column(String(32))
    storage_key: Mapped[str] = mapped_column(String(500))
    original_name: Mapped[str] = mapped_column(String(300), default="")
    page_count: Mapped[int | None] = mapped_column(Integer)
    size_bytes: Mapped[int | None] = mapped_column(Integer)

    mock: Mapped[Mock] = relationship(back_populates="files")


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (UniqueConstraint("mock_id", "number"),)

    id: Mapped[uuid.UUID] = _pk()
    mock_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mocks.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    text_en: Mapped[str | None] = mapped_column(Text)
    text_hi: Mapped[str | None] = mapped_column(Text)
    # {"a": {"en": "...", "hi": "..."}, "b": {...}, ...}
    options: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Points at a subtopic row in ``topics``.
    topic_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("topics.id"))
    question_type_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("question_types.id"))
    excluded: Mapped[bool] = mapped_column(Boolean, default=False)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    page_number: Mapped[int | None] = mapped_column(Integer)
    # Where each option sits on the page, used to match tick marks to options.
    layout: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # text, vision or user
    source: Mapped[str] = mapped_column(String(16), default="text")

    mock: Mapped[Mock] = relationship(back_populates="questions")
    # The rows below are read for every question of a mock on most pages. "selectin"
    # fetches each kind in one query for all the questions loaded together. Left
    # lazy, a 150-question mock cost several hundred round trips to the database.
    topic: Mapped[Topic | None] = relationship(lazy="selectin")
    question_type: Mapped[QuestionType | None] = relationship(lazy="selectin")
    key_entry: Mapped[AnswerKeyEntry | None] = relationship(
        back_populates="question", cascade="all, delete-orphan", uselist=False, lazy="selectin"
    )
    response: Mapped[Response | None] = relationship(
        back_populates="question", cascade="all, delete-orphan", uselist=False, lazy="selectin"
    )
    explanations: Mapped[list[Explanation]] = relationship(
        back_populates="question", cascade="all, delete-orphan", lazy="selectin"
    )
    practice_questions: Mapped[list[PracticeQuestion]] = relationship(
        back_populates="parent_question", cascade="all, delete-orphan"
    )
    beliefs: Mapped[list[Belief]] = relationship(
        back_populates="question", cascade="all, delete-orphan"
    )


class AnswerKeyEntry(Base):
    __tablename__ = "answer_key_entries"

    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True
    )
    correct_option: Mapped[str | None] = mapped_column(String(1))
    # uploaded, ai or user
    source: Mapped[str] = mapped_column(String(16))
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    reason: Mapped[str | None] = mapped_column(Text)
    user_override: Mapped[bool] = mapped_column(Boolean, default=False)

    question: Mapped[Question] = relationship(back_populates="key_entry")


class Response(Base):
    __tablename__ = "responses"

    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True
    )
    # answered, skipped or not_detected
    status: Mapped[str] = mapped_column(String(16), default="not_detected")
    chosen_option: Mapped[str | None] = mapped_column(String(1))
    guessed: Mapped[bool] = mapped_column(Boolean, default=False)
    # response_sheet, annotation, pen_mark or manual
    capture_source: Mapped[str] = mapped_column(String(32), default="manual")
    confidence: Mapped[float] = mapped_column(Float, default=1.0)

    question: Mapped[Question] = relationship(back_populates="response")


class Explanation(Base):
    __tablename__ = "explanations"
    __table_args__ = (UniqueConstraint("question_id", "language"),)

    id: Mapped[uuid.UUID] = _pk()
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), index=True
    )
    language: Mapped[str] = mapped_column(String(16))
    correct_option: Mapped[str] = mapped_column(String(1))
    body: Mapped[dict[str, Any]] = mapped_column(JSON)
    prompt_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = _created()

    question: Mapped[Question] = relationship(back_populates="explanations")


class PracticeQuestion(Base):
    __tablename__ = "practice_questions"

    id: Mapped[uuid.UUID] = _pk()
    parent_question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), index=True
    )
    concept: Mapped[str] = mapped_column(String(300), default="")
    text: Mapped[str] = mapped_column(Text)
    options: Mapped[dict[str, str]] = mapped_column(JSON)
    correct_option: Mapped[str] = mapped_column(String(1))
    explanation: Mapped[str] = mapped_column(Text, default="")
    prompt_version: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = _created()

    parent_question: Mapped[Question] = relationship(back_populates="practice_questions")
    attempts: Mapped[list[PracticeAttempt]] = relationship(
        back_populates="practice_question", cascade="all, delete-orphan"
    )


class PracticeAttempt(Base):
    __tablename__ = "practice_attempts"

    id: Mapped[uuid.UUID] = _pk()
    practice_question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_questions.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    chosen_option: Mapped[str] = mapped_column(String(1))
    correct: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = _created()

    practice_question: Mapped[PracticeQuestion] = relationship(back_populates="attempts")


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    # wrong_key, wrong_explanation, bad_practice_question or other
    kind: Mapped[str] = mapped_column(String(32))
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = _created()


# ---------- beliefs to fix ----------


class Belief(Base):
    """One statement that a wrongly answered question tested, kept as something for
    the user to get right: either their answer showed they took it the wrong way, or
    it did not show what they think and they have yet to be asked."""

    __tablename__ = "beliefs"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    mock_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mocks.id", ondelete="CASCADE"), index=True
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), index=True
    )
    # The answer and key this was worked out from. If either changes it is redone.
    chosen_option: Mapped[str] = mapped_column(String(1))
    correct_option: Mapped[str] = mapped_column(String(1))
    position: Mapped[int] = mapped_column(Integer, default=0)
    statement: Mapped[str] = mapped_column(Text)
    is_true: Mapped[bool] = mapped_column(Boolean)
    correction: Mapped[str] = mapped_column(Text, default="")
    # believed_true or believed_false (the answer showed a wrong view), or unknown
    shown: Mapped[str] = mapped_column(String(16))
    # active, or held when the second check disagreed about whether it is true
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    held_reason: Mapped[str | None] = mapped_column(Text)
    # The true-or-false checks the user has done on it.
    times_checked: Mapped[int] = mapped_column(Integer, default=0)
    streak: Mapped[int] = mapped_column(Integer, default=0)
    cleared: Mapped[bool] = mapped_column(Boolean, default=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    prompt_version: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = _created()

    question: Mapped[Question] = relationship(back_populates="beliefs")


# ---------- question bank and practice tests ----------


class BankQuestion(Base):
    """A practice question shared by every user. It is not tied to a mock or a person.

    It is filed under a subtopic slug. Exams whose topic trees share that slug share
    the question, so one bank serves all of them.
    """

    __tablename__ = "bank_questions"

    id: Mapped[uuid.UUID] = _pk()
    topic_slug: Mapped[str] = mapped_column(String(100))
    subtopic_slug: Mapped[str] = mapped_column(String(100), index=True)
    # The paper it was written for, which sets its style.
    exam_slug: Mapped[str] = mapped_column(String(100))
    question_type: Mapped[str] = mapped_column(String(100), default="")
    # easy, medium or hard, as asked for when it was written.
    difficulty: Mapped[str] = mapped_column(String(8))
    text: Mapped[str] = mapped_column(Text)
    options: Mapped[dict[str, str]] = mapped_column(JSON)
    correct_option: Mapped[str] = mapped_column(String(1))
    # {"summary": "...", "options": [{"key": "a", "is_correct": true, "reason": "..."}]}
    explanation: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # active: may be served. held: failed its check or was reported, never served.
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    # Why it is held: the checker's different answer, or a user's report.
    held_reason: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16), default="ai")
    # A hash of the wording, so the same question is not stored twice.
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    times_answered: Mapped[int] = mapped_column(Integer, default=0)
    times_correct: Mapped[int] = mapped_column(Integer, default=0)
    prompt_version: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = _created()


class PracticeSet(Base):
    """A short test for one user, made of bank questions on their weak subtopics."""

    __tablename__ = "practice_sets"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    exam_paper_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exam_papers.id"))
    # The mock whose report it was made from, if any.
    mock_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mocks.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), default="")
    # preparing (waiting for the worker), writing (the worker has it), ready,
    # finished or failed
    status: Mapped[str] = mapped_column(String(16), default="preparing", index=True)
    size: Mapped[int] = mapped_column(Integer)
    # [{"subtopic_slug", "topic_slug", "subtopic", "topic", "count", "level"}]
    plan: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    notes: Mapped[list[str]] = mapped_column(JSON, default=list)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    correct: Mapped[int | None] = mapped_column(Integer)
    wrong: Mapped[int | None] = mapped_column(Integer)
    skipped: Mapped[int | None] = mapped_column(Integer)
    score: Mapped[float | None] = mapped_column(Float)
    max_score: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = _created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    exam_paper: Mapped[ExamPaper] = relationship(lazy="joined")
    items: Mapped[list[PracticeSetItem]] = relationship(
        back_populates="practice_set",
        cascade="all, delete-orphan",
        order_by="PracticeSetItem.position",
        lazy="selectin",
    )


class PracticeSetItem(Base):
    __tablename__ = "practice_set_items"
    __table_args__ = (UniqueConstraint("practice_set_id", "position"),)

    id: Mapped[uuid.UUID] = _pk()
    practice_set_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_sets.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    bank_question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bank_questions.id"), index=True)
    chosen_option: Mapped[str | None] = mapped_column(String(1))

    practice_set: Mapped[PracticeSet] = relationship(back_populates="items")
    bank_question: Mapped[BankQuestion] = relationship(lazy="selectin")


class BankReport(Base):
    """A user saying a bank question is wrong. One per user and question."""

    __tablename__ = "bank_reports"
    __table_args__ = (UniqueConstraint("bank_question_id", "user_id"),)

    id: Mapped[uuid.UUID] = _pk()
    bank_question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bank_questions.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = _created()


# ---------- pipeline bookkeeping ----------


class Job(Base):
    """One unit of background work. The worker claims queued rows with a row lock."""

    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = _pk()
    mock_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mocks.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(32))
    # queued, running, done or failed
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class AICall(Base):
    """Usage log: one row per AI call, for cost and speed tracking."""

    __tablename__ = "ai_calls"

    id: Mapped[uuid.UUID] = _pk()
    mock_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mocks.id", ondelete="SET NULL"), index=True
    )
    task: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(100))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float | None] = mapped_column(Float)
    prompt_version: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = _created()
