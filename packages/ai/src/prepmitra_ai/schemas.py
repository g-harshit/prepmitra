"""Input and output shapes for every AI task.

Output models are sent to the model as a strict JSON schema, so every field is
required and none has a default. Use ``X | None`` for a value that may be absent.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, create_model

OptionKey = Literal["a", "b", "c", "d"]
Language = Literal["en", "hi"]
ExplanationLanguage = Literal["english", "hinglish"]


# ---------- inputs ----------


@dataclass(frozen=True)
class QuestionInput:
    """A question as given to the model."""

    number: int
    text: str
    options: dict[str, str]


@dataclass(frozen=True)
class AnsweredQuestion:
    """A question with the right option and the one the candidate chose."""

    question: QuestionInput
    correct: str
    chosen: str


@dataclass(frozen=True)
class TagChoice:
    """One allowed tag value."""

    slug: str
    name: str
    description: str = ""


# ---------- outputs ----------


class OptionText(BaseModel):
    key: OptionKey
    text: str


class ExtractedQuestion(BaseModel):
    number: int
    language: Language
    text: str
    options: list[OptionText]


class ExtractedQuestions(BaseModel):
    questions: list[ExtractedQuestion]


class SheetAnswer(BaseModel):
    number: int
    chosen: Literal["a", "b", "c", "d", "skipped"]


class SheetAnswers(BaseModel):
    answers: list[SheetAnswer]


class MarkedAnswer(BaseModel):
    number: int
    marked: Literal["a", "b", "c", "d", "none", "unclear"]
    confidence: float


class MarkedAnswers(BaseModel):
    answers: list[MarkedAnswer]


class KeyAnswer(BaseModel):
    number: int
    correct: OptionKey
    reason: str


class KeyAnswers(BaseModel):
    answers: list[KeyAnswer]


class TagAnswer(BaseModel):
    number: int
    subtopic: str
    question_type: str


class TagAnswers(BaseModel):
    tags: list[TagAnswer]


class OptionExplanation(BaseModel):
    key: OptionKey
    is_correct: bool
    reason: str


class Explanation(BaseModel):
    summary: str
    options: list[OptionExplanation]


class PracticeQuestion(BaseModel):
    concept: str
    text: str
    options: list[OptionText]
    correct: OptionKey
    explanation: str


class PracticeQuestions(BaseModel):
    questions: list[PracticeQuestion]


# What the candidate's answer shows about one statement.
Shown = Literal["believed_true", "believed_false", "unknown"]


class BeliefDraft(BaseModel):
    """One statement a question tested, and what the candidate's answer shows about it."""

    statement: str
    is_true: bool
    shown: Shown
    correction: str


class QuestionBeliefs(BaseModel):
    number: int
    beliefs: list[BeliefDraft]


class QuestionBeliefsList(BaseModel):
    questions: list[QuestionBeliefs]


class StatementVerdict(BaseModel):
    number: int
    is_true: bool
    reason: str


class StatementVerdicts(BaseModel):
    verdicts: list[StatementVerdict]


Difficulty = Literal["easy", "medium", "hard"]


class BankDraft(BaseModel):
    """A new question written for the shared question bank."""

    question_type: str
    text: str
    options: list[OptionText]
    correct: OptionKey
    explanation: Explanation


class BankDrafts(BaseModel):
    questions: list[BankDraft]


def tag_answers_schema(subtopics: list[str], question_types: list[str]) -> type[BaseModel]:
    """Build a TagAnswers schema whose tag fields only accept the given slugs.

    The model then cannot invent a topic or a question type.
    """
    subtopic_type = Literal[tuple(subtopics)]  # type: ignore[valid-type]
    qtype_type = Literal[tuple(question_types)]  # type: ignore[valid-type]
    tag = create_model(
        "TagAnswer",
        number=(int, ...),
        subtopic=(subtopic_type, ...),
        question_type=(qtype_type, ...),
    )
    return create_model("TagAnswers", tags=(list[tag], ...))  # type: ignore[valid-type]


# ---------- call results ----------


@dataclass(frozen=True)
class AIUsage:
    """What one AI call used. Stored against the mock for cost tracking."""

    task: str
    model: str
    input_tokens: int
    output_tokens: int
    duration_ms: int
    prompt_version: str


@dataclass(frozen=True)
class AIResult[T]:
    data: T
    usage: AIUsage


class AIError(RuntimeError):
    """The model refused, returned nothing usable, or the call failed."""
