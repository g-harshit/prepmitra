"""OpenAI implementation of the AI interface.

Uses the Responses API with Structured Outputs: each call passes a Pydantic
model as ``text_format`` and reads the validated object from ``output_parsed``.
"""

from __future__ import annotations

import base64
import time
from typing import Any, TypeVar

from pydantic import BaseModel

from . import prompts
from .schemas import (
    AIError,
    AIResult,
    AIUsage,
    AnsweredQuestion,
    BankDraft,
    BankDrafts,
    Difficulty,
    Explanation,
    ExplanationLanguage,
    ExtractedQuestion,
    ExtractedQuestions,
    KeyAnswer,
    KeyAnswers,
    MarkedAnswer,
    MarkedAnswers,
    PracticeQuestion,
    PracticeQuestions,
    QuestionBeliefs,
    QuestionBeliefsList,
    QuestionInput,
    SheetAnswer,
    SheetAnswers,
    StatementVerdict,
    StatementVerdicts,
    TagAnswer,
    TagChoice,
    tag_answers_schema,
)

M = TypeVar("M", bound=BaseModel)

# An invalid or empty reply is retried once, then counted as a failure.
MAX_ATTEMPTS = 2


def _text(text: str) -> dict[str, Any]:
    return {"type": "input_text", "text": text}


def _image(png: bytes, detail: str) -> dict[str, Any]:
    encoded = base64.b64encode(png).decode("ascii")
    return {
        "type": "input_image",
        "image_url": f"data:image/png;base64,{encoded}",
        "detail": detail,
    }


def format_questions(questions: list[QuestionInput]) -> str:
    """Render questions as plain text for a prompt."""
    blocks = []
    for q in questions:
        lines = [f"Question {q.number}:", q.text.strip()]
        for key in sorted(q.options):
            lines.append(f"({key}) {q.options[key].strip()}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


class OpenAIProvider:
    name = "openai"

    def __init__(
        self,
        api_key: str,
        model: str,
        vision_model: str | None = None,
        image_detail: str = "high",
        client: Any | None = None,
    ) -> None:
        self._api_key = api_key
        self._made_client = client
        self._model = model
        self._vision_model = vision_model or model
        self._image_detail = image_detail

    @property
    def _client(self) -> Any:
        # Made on first use: loading the OpenAI library takes over a second of
        # processor time, and a start-up should not pay for it.
        if self._made_client is None:
            from openai import OpenAI

            self._made_client = OpenAI(api_key=self._api_key)
        return self._made_client

    # ---------- shared call ----------

    def _call(
        self,
        task: str,
        system: str,
        content: list[dict[str, Any]],
        schema: type[M],
        model: str,
    ) -> AIResult[M]:
        last_error = "no reply"
        for _ in range(MAX_ATTEMPTS):
            started = time.monotonic()
            try:
                response = self._client.responses.parse(
                    model=model,
                    input=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": content},
                    ],
                    text_format=schema,
                )
            except Exception as exc:  # network, rate limit, schema rejection
                last_error = f"{type(exc).__name__}: {exc}"
                continue
            parsed = getattr(response, "output_parsed", None)
            if parsed is None:
                status = getattr(response, "status", "unknown")
                last_error = f"no structured output (status: {status})"
                continue
            usage = getattr(response, "usage", None)
            return AIResult(
                data=parsed,
                usage=AIUsage(
                    task=task,
                    model=model,
                    input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
                    output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
                    duration_ms=int((time.monotonic() - started) * 1000),
                    prompt_version=prompts.PROMPT_VERSION,
                ),
            )
        raise AIError(f"{task} failed: {last_error}")

    @staticmethod
    def _with(result: AIResult[Any], data: Any) -> AIResult[Any]:
        return AIResult(data=data, usage=result.usage)

    # ---------- tasks ----------

    def read_questions(self, page_images: list[bytes]) -> AIResult[list[ExtractedQuestion]]:
        content = [_text("Read the questions on these pages.")]
        content += [_image(png, self._image_detail) for png in page_images]
        result = self._call(
            "read_questions",
            prompts.READ_QUESTIONS,
            content,
            ExtractedQuestions,
            self._vision_model,
        )
        return self._with(result, result.data.questions)

    def read_response_sheet(
        self, text: str | None, page_images: list[bytes]
    ) -> AIResult[list[SheetAnswer]]:
        content: list[dict[str, Any]] = []
        if text and text.strip():
            content.append(_text("Response sheet text:\n\n" + text))
            model = self._model
        else:
            content.append(_text("Read the candidate's chosen options from these pages."))
            content += [_image(png, self._image_detail) for png in page_images]
            model = self._vision_model
        result = self._call(
            "read_response_sheet", prompts.READ_RESPONSE_SHEET, content, SheetAnswers, model
        )
        return self._with(result, result.data.answers)

    def detect_marks(
        self, page_image: bytes, question_numbers: list[int]
    ) -> AIResult[list[MarkedAnswer]]:
        numbers = ", ".join(str(n) for n in question_numbers)
        content = [
            _text(f"Questions on this page: {numbers}. Report the marked option for each."),
            _image(page_image, self._image_detail),
        ]
        result = self._call(
            "detect_marks", prompts.DETECT_MARKS, content, MarkedAnswers, self._vision_model
        )
        wanted = set(question_numbers)
        return self._with(result, [a for a in result.data.answers if a.number in wanted])

    def answer_questions(
        self, exam: str, questions: list[QuestionInput]
    ) -> AIResult[list[KeyAnswer]]:
        result = self._call(
            "answer_questions",
            prompts.ANSWER_QUESTIONS.format(exam=exam),
            [_text(format_questions(questions))],
            KeyAnswers,
            self._model,
        )
        wanted = {q.number for q in questions}
        return self._with(result, [a for a in result.data.answers if a.number in wanted])

    def tag_questions(
        self,
        exam: str,
        questions: list[QuestionInput],
        subtopics: list[TagChoice],
        question_types: list[TagChoice],
    ) -> AIResult[list[TagAnswer]]:
        schema = tag_answers_schema([s.slug for s in subtopics], [t.slug for t in question_types])
        subtopic_lines = "\n".join(f"- {s.slug}: {s.name}" for s in subtopics)
        type_lines = "\n".join(f"- {t.slug}: {t.name}. {t.description}" for t in question_types)
        body = (
            f"Subtopics:\n{subtopic_lines}\n\nQuestion types:\n{type_lines}\n\n"
            f"Questions:\n\n{format_questions(questions)}"
        )
        result = self._call(
            "tag_questions",
            prompts.TAG_QUESTIONS.format(exam=exam),
            [_text(body)],
            schema,
            self._model,
        )
        wanted = {q.number for q in questions}
        tags = [
            TagAnswer(number=t.number, subtopic=t.subtopic, question_type=t.question_type)
            for t in result.data.tags  # type: ignore[attr-defined]
            if t.number in wanted
        ]
        return self._with(result, tags)

    def explain(
        self,
        exam: str,
        question: QuestionInput,
        correct_option: str,
        language: ExplanationLanguage,
    ) -> AIResult[Explanation]:
        system = prompts.EXPLAIN.format(exam=exam, language_rule=prompts.LANGUAGE_RULES[language])
        body = f"{format_questions([question])}\n\nCorrect option: ({correct_option})"
        return self._call("explain", system, [_text(body)], Explanation, self._model)

    def practice_questions(
        self,
        exam: str,
        question: QuestionInput,
        correct_option: str,
        paper_language: str,
        count: int,
    ) -> AIResult[list[PracticeQuestion]]:
        system = prompts.PRACTICE_QUESTIONS.format(
            exam=exam, count=count, paper_language=paper_language
        )
        body = f"{format_questions([question])}\n\nCorrect option: ({correct_option})"
        result = self._call(
            "practice_questions", system, [_text(body)], PracticeQuestions, self._model
        )
        return self._with(result, result.data.questions[:count])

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
        type_lines = "\n".join(f"- {t.slug}: {t.name}. {t.description}" for t in question_types)
        body = (
            f"Topic: {topic}\nSubtopic: {subtopic}\nDifficulty: {difficulty}\n"
            f"Questions to write: {count}\n\nQuestion types:\n{type_lines}"
        )
        if already_written:
            listed = "\n".join(f"- {text[:200]}" for text in already_written[:40])
            body += f"\n\nAlready written, do not repeat:\n{listed}"
        result = self._call(
            "write_questions",
            prompts.WRITE_QUESTIONS.format(exam=exam),
            [_text(body)],
            BankDrafts,
            self._model,
        )
        return self._with(result, result.data.questions[:count])

    def find_beliefs(
        self, exam: str, questions: list[AnsweredQuestion]
    ) -> AIResult[list[QuestionBeliefs]]:
        body = "\n\n".join(
            f"{format_questions([item.question])}\n"
            f"Correct option: ({item.correct})\nThe candidate chose: ({item.chosen})"
            for item in questions
        )
        result = self._call(
            "find_beliefs",
            prompts.FIND_BELIEFS.format(exam=exam),
            [_text(body)],
            QuestionBeliefsList,
            self._model,
        )
        wanted = {item.question.number for item in questions}
        return self._with(result, [q for q in result.data.questions if q.number in wanted])

    def judge_statements(
        self, exam: str, statements: list[tuple[int, str]]
    ) -> AIResult[list[StatementVerdict]]:
        body = "\n".join(f"{number}. {text}" for number, text in statements)
        result = self._call(
            "judge_statements",
            prompts.JUDGE_STATEMENTS.format(exam=exam),
            [_text(body)],
            StatementVerdicts,
            self._model,
        )
        wanted = {number for number, _ in statements}
        return self._with(result, [v for v in result.data.verdicts if v.number in wanted])
