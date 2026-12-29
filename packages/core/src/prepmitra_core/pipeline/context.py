"""What every pipeline stage needs: the database, storage, AI and settings."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

from prepmitra_ai import AIError, AIProvider, AIUsage, QuestionInput
from sqlalchemy.orm import Session

from ..models import AICall, Mock, Question
from ..settings import Settings
from ..storage import Storage


class StageFailure(RuntimeError):
    """A stage cannot succeed and retrying will not help. The text is shown to the user."""


@dataclass
class PipelineContext:
    session: Session
    storage: Storage
    ai: AIProvider | None
    settings: Settings

    def log_usage(self, mock_id: uuid.UUID | None, usage: AIUsage) -> None:
        cost = None
        prices = (
            self.settings.ai_input_price_per_million,
            self.settings.ai_output_price_per_million,
        )
        if any(prices):
            cost = (usage.input_tokens * prices[0] + usage.output_tokens * prices[1]) / 1_000_000
        self.session.add(
            AICall(
                mock_id=mock_id,
                task=usage.task,
                model=usage.model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                duration_ms=usage.duration_ms,
                cost_usd=cost,
                prompt_version=usage.prompt_version,
            )
        )


def add_note(mock: Mock, note: str) -> None:
    """Attach a plain-language note to the mock, shown to the user with the report."""
    notes = list(mock.notes or [])
    if note not in notes:
        notes.append(note)
    mock.notes = notes


def paper_language(question: Question) -> str:
    """The language a question should be shown to the model in."""
    return "en" if question.text_en else "hi"


def question_input(question: Question) -> QuestionInput:
    """A question as given to the model: English when present, otherwise Hindi."""
    language = paper_language(question)
    text = (question.text_en if language == "en" else question.text_hi) or ""
    options = {
        key: (value.get(language) or next(iter(value.values()), ""))
        for key, value in sorted((question.options or {}).items())
    }
    return QuestionInput(number=question.number, text=text, options=options)


def ask_together[T](
    calls: list[Callable[[], T]], workers: int
) -> Iterator[tuple[int, T | AIError]]:
    """Make AI requests a few at a time. Yields each one's position and its answer,
    or the AIError it ended with, as soon as it is back.

    Only the requests themselves run on other threads. Build what they need before
    calling this and store what they return in the loop that reads it, because a
    database session must stay on one thread.
    """
    if workers <= 1 or len(calls) <= 1:
        for position, call in enumerate(calls):
            try:
                yield position, call()
            except AIError as exc:
                yield position, exc
        return
    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="ai")
    try:
        waiting = {pool.submit(call): position for position, call in enumerate(calls)}
        for done in as_completed(waiting):
            try:
                yield waiting[done], done.result()
            except AIError as exc:
                yield waiting[done], exc
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def chunks(items: list, size: int) -> list[list]:
    return [items[i : i + size] for i in range(0, len(items), size)]
