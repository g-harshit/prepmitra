"""The one interface the pipeline uses for AI work.

The pipeline never imports a vendor SDK. To change vendor, write another class
with these methods and return it from ``build_provider``.
"""

from __future__ import annotations

from typing import Protocol

from .schemas import (
    AIResult,
    AnsweredQuestion,
    BankDraft,
    Difficulty,
    Explanation,
    ExplanationLanguage,
    ExtractedQuestion,
    KeyAnswer,
    MarkedAnswer,
    PracticeQuestion,
    QuestionBeliefs,
    QuestionInput,
    SheetAnswer,
    StatementVerdict,
    TagAnswer,
    TagChoice,
)


class AIProvider(Protocol):
    name: str

    def read_questions(self, page_images: list[bytes]) -> AIResult[list[ExtractedQuestion]]:
        """Read the questions printed on scanned pages (PNG bytes)."""
        ...

    def read_response_sheet(
        self, text: str | None, page_images: list[bytes]
    ) -> AIResult[list[SheetAnswer]]:
        """Read the candidate's chosen options from a response sheet."""
        ...

    def detect_marks(
        self, page_image: bytes, question_numbers: list[int]
    ) -> AIResult[list[MarkedAnswer]]:
        """Find the option marked by pen for each listed question on one page."""
        ...

    def answer_questions(
        self, exam: str, questions: list[QuestionInput]
    ) -> AIResult[list[KeyAnswer]]:
        """Decide the correct option for each question."""
        ...

    def tag_questions(
        self,
        exam: str,
        questions: list[QuestionInput],
        subtopics: list[TagChoice],
        question_types: list[TagChoice],
    ) -> AIResult[list[TagAnswer]]:
        """Pick a subtopic and question type for each question from fixed lists."""
        ...

    def explain(
        self,
        exam: str,
        question: QuestionInput,
        correct_option: str,
        language: ExplanationLanguage,
    ) -> AIResult[Explanation]:
        """Explain why the correct option is right and each other option is wrong."""
        ...

    def practice_questions(
        self,
        exam: str,
        question: QuestionInput,
        correct_option: str,
        paper_language: str,
        count: int,
    ) -> AIResult[list[PracticeQuestion]]:
        """Write new questions on the concepts in the question's other options."""
        ...

    def write_questions(
        self,
        exam: str,
        topic: str,
        subtopic: str,
        difficulty: Difficulty,
        question_types: list[TagChoice],
        count: int,
        already_written: list[str],
    ) -> AIResult[list[BankDraft]]:
        """Write new questions on one subtopic for the shared question bank."""
        ...

    def find_beliefs(
        self, exam: str, questions: list[AnsweredQuestion]
    ) -> AIResult[list[QuestionBeliefs]]:
        """Break each question into the statements it tested, with what the answer shows."""
        ...

    def judge_statements(
        self, exam: str, statements: list[tuple[int, str]]
    ) -> AIResult[list[StatementVerdict]]:
        """Say whether each numbered statement is true, without any other context."""
        ...
