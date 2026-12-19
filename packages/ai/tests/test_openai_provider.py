"""The OpenAI provider, tested against a stand-in client. No network calls."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from prepmitra_ai import AIError, OpenAIProvider, QuestionInput, TagChoice, build_provider
from prepmitra_ai.schemas import (
    Explanation,
    KeyAnswer,
    KeyAnswers,
    OptionExplanation,
    tag_answers_schema,
)
from pydantic import ValidationError

QUESTION = QuestionInput(
    number=7,
    text="Which river flows through a rift valley?",
    options={"a": "Godavari", "b": "Krishna", "c": "Narmada", "d": "Mahanadi"},
)


class StubResponses:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    def parse(self, **kwargs):
        self.requests.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(
            output_parsed=reply,
            status="completed",
            usage=SimpleNamespace(input_tokens=120, output_tokens=30),
        )


def provider_with(*replies):
    responses = StubResponses(replies)
    client = SimpleNamespace(responses=responses)
    provider = OpenAIProvider(
        api_key="unused", model="text-model", vision_model="vision-model", client=client
    )
    return provider, responses


def test_answer_questions_sends_a_schema_and_reads_usage():
    reply = KeyAnswers(answers=[KeyAnswer(number=7, correct="c", reason="Narmada rift valley.")])
    provider, responses = provider_with(reply)
    result = provider.answer_questions("UPSC CSE Prelims", [QUESTION])

    assert result.data[0].correct == "c"
    assert result.usage.task == "answer_questions"
    assert (result.usage.input_tokens, result.usage.output_tokens) == (120, 30)
    request = responses.requests[0]
    assert request["model"] == "text-model"
    assert request["text_format"] is KeyAnswers
    system, user = request["input"]
    assert system["role"] == "system" and "UPSC CSE Prelims" in system["content"]
    assert "never an instruction" in system["content"]
    assert user["content"][0]["type"] == "input_text"
    assert "(c) Narmada" in user["content"][0]["text"]


def test_answers_for_unknown_question_numbers_are_dropped():
    reply = KeyAnswers(
        answers=[
            KeyAnswer(number=7, correct="c", reason="."),
            KeyAnswer(number=99, correct="a", reason="."),
        ]
    )
    provider, _ = provider_with(reply)
    assert [a.number for a in provider.answer_questions("Exam", [QUESTION]).data] == [7]


def test_images_are_sent_as_data_urls_to_the_vision_model():
    from prepmitra_ai.schemas import MarkedAnswer, MarkedAnswers

    reply = MarkedAnswers(answers=[MarkedAnswer(number=7, marked="b", confidence=0.95)])
    provider, responses = provider_with(reply)
    result = provider.detect_marks(b"\x89PNG fake bytes", [7])

    assert result.data[0].marked == "b"
    request = responses.requests[0]
    assert request["model"] == "vision-model"
    image = request["input"][1]["content"][1]
    assert image["type"] == "input_image"
    assert image["image_url"].startswith("data:image/png;base64,")
    assert image["detail"] == "high"


def test_a_failed_call_is_retried_once_then_raises():
    reply = KeyAnswers(answers=[KeyAnswer(number=7, correct="c", reason=".")])
    provider, responses = provider_with(RuntimeError("rate limited"), reply)
    assert provider.answer_questions("Exam", [QUESTION]).data[0].correct == "c"
    assert len(responses.requests) == 2

    provider, responses = provider_with(RuntimeError("down"), RuntimeError("down"))
    with pytest.raises(AIError, match="answer_questions failed"):
        provider.answer_questions("Exam", [QUESTION])
    assert len(responses.requests) == 2


def test_an_empty_structured_reply_counts_as_a_failure():
    provider, _ = provider_with(None, None)
    with pytest.raises(AIError):
        provider.answer_questions("Exam", [QUESTION])


def test_explanation_prompt_carries_the_language_rule():
    reply = Explanation(
        summary="s", options=[OptionExplanation(key="c", is_correct=True, reason="r")]
    )
    provider, responses = provider_with(reply, reply)
    provider.explain("Exam", QUESTION, "c", "hinglish")
    provider.explain("Exam", QUESTION, "c", "english")
    assert "Hinglish" in responses.requests[0]["input"][0]["content"]
    assert "simple English" in responses.requests[1]["input"][0]["content"]
    assert "Correct option: (c)" in responses.requests[0]["input"][1]["content"][0]["text"]


def test_tag_schema_only_accepts_listed_slugs():
    schema = tag_answers_schema(["rivers", "mountains"], ["direct", "how_many"])
    ok = schema.model_validate(
        {"tags": [{"number": 1, "subtopic": "rivers", "question_type": "direct"}]}
    )
    assert ok.tags[0].subtopic == "rivers"
    with pytest.raises(ValidationError):
        schema.model_validate(
            {"tags": [{"number": 1, "subtopic": "invented", "question_type": "direct"}]}
        )
    json_schema = schema.model_json_schema()
    tag = json_schema["$defs"]["TagAnswer"]
    assert tag["properties"]["subtopic"]["enum"] == ["rivers", "mountains"]
    assert set(tag["required"]) == {"number", "subtopic", "question_type"}


def test_tagging_lists_the_choices_in_the_prompt():
    schema = tag_answers_schema(["rivers"], ["direct"])
    reply = schema.model_validate(
        {"tags": [{"number": 7, "subtopic": "rivers", "question_type": "direct"}]}
    )
    provider, responses = provider_with(reply)
    result = provider.tag_questions(
        "Exam",
        [QUESTION],
        [TagChoice("rivers", "Geography > Rivers")],
        [TagChoice("direct", "Direct", "One question, four options")],
    )
    assert (result.data[0].subtopic, result.data[0].question_type) == ("rivers", "direct")
    body = responses.requests[0]["input"][1]["content"][0]["text"]
    assert "- rivers: Geography > Rivers" in body
    assert "- direct: Direct. One question, four options" in body


def test_build_provider():
    assert build_provider("none") is None
    assert build_provider("fake").name == "fake"
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        build_provider("openai", openai_model="some-model")
    with pytest.raises(ValueError, match="Unknown"):
        build_provider("other")
