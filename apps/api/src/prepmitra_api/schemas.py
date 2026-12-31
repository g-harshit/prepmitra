"""Request and response shapes for the API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

OptionKey = Literal["a", "b", "c", "d"]
FileKind = Literal["paper", "answer_key", "response_sheet"]
ExplanationLanguage = Literal["english", "hinglish"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth ----------


class GoogleSignIn(BaseModel):
    credential: str


class DevSignIn(BaseModel):
    email: str = "dev@prepmitra.local"
    name: str = "Local Developer"


class UserOut(Out):
    id: uuid.UUID
    email: str
    name: str
    explanation_language: ExplanationLanguage


class SignedIn(UserOut):
    """The user, and the session token for a website that calls the API from another
    address. There a cookie would be a third-party cookie, which browsers block, so
    the website keeps this and sends it as "Authorization: Bearer <token>"."""

    token: str


class UserUpdate(BaseModel):
    explanation_language: ExplanationLanguage


class PublicConfig(BaseModel):
    google_client_id: str
    dev_login: bool
    ai_enabled: bool
    ai_provider: str
    # Why AI is off, when it was asked for but could not start.
    ai_note: str = ""
    max_file_mb: int
    max_pages: int


# ---------- exams ----------


class PaperOut(BaseModel):
    id: uuid.UUID
    slug: str
    paper_name: str
    question_count: int
    marks_per_question: float
    penalty_per_wrong: float


class ExamOut(BaseModel):
    exam_name: str
    papers: list[PaperOut]


class ExamRequestIn(BaseModel):
    exam_name: str = Field(min_length=2, max_length=200)


# ---------- mocks ----------


class MockCreate(BaseModel):
    exam_paper_id: uuid.UUID
    title: str = Field(default="", max_length=200)
    provider_name: str = Field(default="", max_length=200)
    files: list[FileKind] = Field(default_factory=lambda: ["paper"])


class UploadTarget(BaseModel):
    url: str
    method: str = "PUT"
    headers: dict[str, str]


class MockCounts(BaseModel):
    questions: int = 0
    excluded: int = 0
    low_confidence_questions: int = 0
    not_detected: int = 0
    low_confidence_answers: int = 0


class MockOut(BaseModel):
    id: uuid.UUID
    title: str
    provider_name: str
    status: str
    failure_reason: str | None
    exam_name: str
    paper_name: str
    expected_questions: int
    key_source: str
    answers_source: str
    score: float | None
    max_score: float | None
    notes: list[str]
    files: list[str]
    counts: MockCounts
    created_at: datetime


class MockCreated(BaseModel):
    mock: MockOut
    uploads: dict[str, UploadTarget]


class ResponseOut(BaseModel):
    status: Literal["answered", "skipped", "not_detected"]
    chosen_option: OptionKey | None
    guessed: bool
    capture_source: str
    confidence: float


class KeyOut(BaseModel):
    correct_option: OptionKey | None
    source: str
    confidence: float
    reason: str | None
    user_override: bool


class QuestionOut(BaseModel):
    id: uuid.UUID
    number: int
    text_en: str | None
    text_hi: str | None
    options: dict[str, dict[str, str]]
    excluded: bool
    confidence: float
    page_number: int | None
    source: str
    topic: str | None
    subtopic: str | None
    question_type: str | None
    response: ResponseOut | None
    # The key and the outcome are sent only once the report is ready.
    key: KeyOut | None
    outcome: str | None
    has_explanation: bool


class QuestionUpdate(BaseModel):
    text_en: str | None = None
    text_hi: str | None = None
    options: dict[OptionKey, dict[Literal["en", "hi"], str]] | None = None
    excluded: bool | None = None


class ResponseIn(BaseModel):
    question_id: uuid.UUID
    status: Literal["answered", "skipped", "not_detected"]
    chosen_option: OptionKey | None = None
    guessed: bool = False


class ResponsesIn(BaseModel):
    responses: list[ResponseIn]


class ConfirmResponsesIn(BaseModel):
    # Treat every question still marked "not detected" as skipped.
    skip_undetected: bool = False


class KeyUpdate(BaseModel):
    correct_option: OptionKey | None


# ---------- learning ----------


class OptionExplanationOut(BaseModel):
    key: str
    is_correct: bool
    reason: str


class ExplanationOut(BaseModel):
    language: str
    correct_option: str
    summary: str
    options: list[OptionExplanationOut]


class PracticeQuestionOut(BaseModel):
    id: uuid.UUID
    concept: str
    text: str
    options: dict[str, str]
    # Present once the user has attempted the question.
    attempt: dict[str, Any] | None


class PracticeAttemptIn(BaseModel):
    chosen_option: OptionKey


class PracticeAttemptOut(BaseModel):
    correct: bool
    correct_option: str
    explanation: str


class FeedbackIn(BaseModel):
    question_id: uuid.UUID
    kind: Literal["wrong_key", "wrong_explanation", "bad_practice_question", "other"]
    note: str = Field(default="", max_length=2000)


# ---------- practice tests ----------


class PracticeSetCreate(BaseModel):
    # Make the test from this mock's weak subtopics, or give the exam and subtopics.
    mock_id: uuid.UUID | None = None
    exam_paper_id: uuid.UUID | None = None
    subtopics: list[str] | None = Field(default=None, max_length=10)
    size: int = Field(default=15, ge=5, le=30)


class PracticePlanRow(BaseModel):
    subtopic_slug: str
    topic: str
    subtopic: str
    count: int
    level: str


class PracticeItemOut(BaseModel):
    id: uuid.UUID
    position: int
    topic: str
    subtopic: str
    text: str
    options: dict[str, str]
    chosen_option: str | None
    # Sent only once the test is finished.
    correct_option: str | None
    explanation: ExplanationOut | None
    reported: bool


class PracticeSetSummary(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    exam_name: str
    paper_name: str
    mock_id: uuid.UUID | None
    size: int
    questions: int
    plan: list[PracticePlanRow]
    notes: list[str]
    failure_reason: str | None
    correct: int | None
    wrong: int | None
    skipped: int | None
    score: float | None
    max_score: float | None
    created_at: datetime
    finished_at: datetime | None


class PracticeSetOut(PracticeSetSummary):
    items: list[PracticeItemOut]


class PracticeAnswerIn(BaseModel):
    item_id: uuid.UUID
    chosen_option: OptionKey | None


class PracticeAnswersIn(BaseModel):
    answers: list[PracticeAnswerIn]


class PracticeReportIn(BaseModel):
    note: str = Field(default="", max_length=2000)


# ---------- beliefs to fix ----------


class BeliefOut(BaseModel):
    id: uuid.UUID
    statement: str
    topic: str | None
    subtopic: str | None
    mock_id: uuid.UUID
    mock_title: str
    question_number: int
    # believed_true or believed_false: the answer on the paper showed a wrong view.
    # unknown: it did not show what the user thinks.
    shown: str
    # Hidden until the user has been asked, when the paper did not show their view.
    is_true: bool | None
    correction: str | None
    times_checked: int
    streak: int
    cleared: bool
    due: bool


class BeliefCounts(BaseModel):
    wrong: int  # shown on paper to be held wrongly, not yet cleared
    unchecked: int  # the paper did not show the user's view, and they were never asked
    due: int
    cleared: int
    total: int


class BeliefLedger(BaseModel):
    # For one mock: whether its statements are being worked out, and whether they ever were.
    building: bool
    built: bool
    counts: BeliefCounts
    items: list[BeliefOut]


class BeliefCard(BaseModel):
    id: uuid.UUID
    statement: str
    topic: str | None
    subtopic: str | None


class BeliefCheckIn(BaseModel):
    answer: bool


class BeliefCheckOut(BaseModel):
    right: bool
    is_true: bool
    correction: str
    streak: int
    cleared: bool
