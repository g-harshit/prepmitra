"""AI layer: one interface, an OpenAI implementation and an offline stand-in."""

from __future__ import annotations

from .fake import FakeProvider
from .openai_provider import OpenAIProvider
from .prompts import PROMPT_VERSION
from .provider import AIProvider
from .schemas import (
    AIError,
    AIResult,
    AIUsage,
    AnsweredQuestion,
    BankDraft,
    BeliefDraft,
    Difficulty,
    Explanation,
    ExtractedQuestion,
    KeyAnswer,
    MarkedAnswer,
    OptionExplanation,
    OptionText,
    PracticeQuestion,
    QuestionBeliefs,
    QuestionInput,
    SheetAnswer,
    StatementVerdict,
    TagAnswer,
    TagChoice,
)

__all__ = [
    "PROMPT_VERSION",
    "AIError",
    "AIProvider",
    "AIResult",
    "AIUsage",
    "AnsweredQuestion",
    "BankDraft",
    "BeliefDraft",
    "Difficulty",
    "Explanation",
    "ExtractedQuestion",
    "FakeProvider",
    "KeyAnswer",
    "MarkedAnswer",
    "OpenAIProvider",
    "OptionExplanation",
    "OptionText",
    "PracticeQuestion",
    "QuestionBeliefs",
    "QuestionInput",
    "SheetAnswer",
    "StatementVerdict",
    "TagAnswer",
    "TagChoice",
    "build_provider",
]


def build_provider(
    kind: str,
    *,
    openai_api_key: str = "",
    openai_model: str = "",
    openai_vision_model: str = "",
    openai_image_detail: str = "high",
) -> AIProvider | None:
    """Return the configured provider, or None when AI is switched off.

    With no provider the app still runs: the user uploads an answer key and
    types in their answers, and questions are left untagged.
    """
    if kind == "none":
        return None
    if kind == "fake":
        return FakeProvider()
    if kind == "openai":
        if not openai_api_key:
            raise ValueError("AI_PROVIDER is 'openai' but OPENAI_API_KEY is not set")
        if not openai_model:
            raise ValueError("AI_PROVIDER is 'openai' but OPENAI_MODEL is not set")
        return OpenAIProvider(
            api_key=openai_api_key,
            model=openai_model,
            vision_model=openai_vision_model or None,
            image_detail=openai_image_detail,
        )
    raise ValueError(f"Unknown AI_PROVIDER: {kind!r}")
