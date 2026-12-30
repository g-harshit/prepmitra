"""An offline stand-in for the AI provider.

It makes no network calls and its answers are NOT real analysis. It exists so
the whole flow can be run and tested without an API key or any cost. Set
``AI_PROVIDER=fake`` to use it.
"""

from __future__ import annotations

import hashlib

from . import prompts
from .schemas import (
    AIResult,
    AIUsage,
    AnsweredQuestion,
    BankDraft,
    BeliefDraft,
    Difficulty,
    Explanation,
    ExplanationLanguage,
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

KEYS = ["a", "b", "c", "d"]


def _pick(seed: str, count: int) -> int:
    return int(hashlib.sha256(seed.encode()).hexdigest(), 16) % count


class FakeProvider:
    name = "fake"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def _result(self, task: str, data):  # noqa: ANN001, ANN202
        self.calls.append(task)
        usage = AIUsage(
            task=task,
            model="fake",
            input_tokens=0,
            output_tokens=0,
            duration_ms=0,
            prompt_version=prompts.PROMPT_VERSION,
        )
        return AIResult(data=data, usage=usage)

    def read_questions(self, page_images: list[bytes]) -> AIResult[list[ExtractedQuestion]]:
        return self._result("read_questions", [])

    def read_response_sheet(
        self, text: str | None, page_images: list[bytes]
    ) -> AIResult[list[SheetAnswer]]:
        return self._result("read_response_sheet", [])

    def detect_marks(
        self, page_image: bytes, question_numbers: list[int]
    ) -> AIResult[list[MarkedAnswer]]:
        answers = [MarkedAnswer(number=n, marked="none", confidence=0.0) for n in question_numbers]
        return self._result("detect_marks", answers)

    def answer_questions(
        self, exam: str, questions: list[QuestionInput]
    ) -> AIResult[list[KeyAnswer]]:
        answers = [
            KeyAnswer(
                number=q.number,
                correct=KEYS[_pick(q.text, 4)],  # type: ignore[arg-type]
                reason="Placeholder answer from the offline provider. Not a real answer.",
            )
            for q in questions
        ]
        return self._result("answer_questions", answers)

    def tag_questions(
        self,
        exam: str,
        questions: list[QuestionInput],
        subtopics: list[TagChoice],
        question_types: list[TagChoice],
    ) -> AIResult[list[TagAnswer]]:
        tags = []
        for q in questions:
            text = q.text.lower()
            if "match" in text or "pairs" in text:
                qtype = "match_the_following"
            elif "how many" in text:
                qtype = "how_many"
            elif "assertion" in text or "statement-i" in text.replace(" ", ""):
                qtype = "assertion_reason"
            elif "statements" in text:
                qtype = "statement_based"
            else:
                qtype = "direct"
            allowed = {t.slug for t in question_types}
            if qtype not in allowed:
                qtype = question_types[0].slug
            tags.append(
                TagAnswer(
                    number=q.number,
                    subtopic=subtopics[_pick(q.text, len(subtopics))].slug,
                    question_type=qtype,
                )
            )
        return self._result("tag_questions", tags)

    def explain(
        self,
        exam: str,
        question: QuestionInput,
        correct_option: str,
        language: ExplanationLanguage,
    ) -> AIResult[Explanation]:
        options = [
            OptionExplanation(
                key=key,  # type: ignore[arg-type]
                is_correct=key == correct_option,
                reason=(
                    "Placeholder explanation from the offline provider."
                    if language == "english"
                    else "Offline provider ka placeholder explanation."
                ),
            )
            for key in sorted(question.options)
        ]
        summary = (
            f"Placeholder explanation for question {question.number}. "
            "Set AI_PROVIDER=openai for real explanations."
        )
        return self._result("explain", Explanation(summary=summary, options=options))

    def practice_questions(
        self,
        exam: str,
        question: QuestionInput,
        correct_option: str,
        paper_language: str,
        count: int,
    ) -> AIResult[list[PracticeQuestion]]:
        others = [k for k in sorted(question.options) if k != correct_option][:count]
        items = [
            PracticeQuestion(
                concept=question.options[key][:60],
                text=f"Placeholder practice question about: {question.options[key]}",
                options=[OptionText(key=k, text=f"Option {k.upper()}") for k in KEYS],  # type: ignore[arg-type]
                correct="a",
                explanation="Placeholder from the offline provider.",
            )
            for key in others
        ]
        return self._result("practice_questions", items)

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
        drafts = []
        for offset in range(count):
            number = len(already_written) + offset + 1
            text = f"Placeholder {difficulty} question {number} on {subtopic} ({exam})."
            # The offline answer_questions picks its answer from the text the same way,
            # so the check agrees. Every fifth question is given a different answer,
            # which is how a question that fails its check is tried out.
            agreed = _pick(text, 4)
            correct = KEYS[agreed if number % 5 else (agreed + 1) % 4]
            drafts.append(
                BankDraft(
                    question_type=question_types[0].slug if question_types else "direct",
                    text=text,
                    options=[
                        OptionText(key=k, text=f"Option {k.upper()} for question {number}")  # type: ignore[arg-type]
                        for k in KEYS
                    ],
                    correct=correct,  # type: ignore[arg-type]
                    explanation=Explanation(
                        summary="Placeholder explanation from the offline provider.",
                        options=[
                            OptionExplanation(
                                key=k,  # type: ignore[arg-type]
                                is_correct=k == correct,
                                reason="Placeholder reason from the offline provider.",
                            )
                            for k in KEYS
                        ],
                    ),
                )
            )
        return self._result("write_questions", drafts)

    def find_beliefs(
        self, exam: str, questions: list[AnsweredQuestion]
    ) -> AIResult[list[QuestionBeliefs]]:
        found = []
        for item in questions:
            number = item.question.number
            # Three statements for each question: one the answer shows was taken wrongly,
            # one the answer does not settle, and one this provider's own check will
            # disagree with (see judge_statements), which is how a held one is tried out.
            drafts = [
                ("the chosen option", "believed_true", False),
                ("the correct option", "unknown", True),
                ("a doubtful point", "believed_false", True),
            ]
            found.append(
                QuestionBeliefs(
                    number=number,
                    beliefs=[
                        BeliefDraft(
                            statement=f"Placeholder statement about {what} of question {number}.",
                            is_true=is_true,
                            shown=shown,  # type: ignore[arg-type]
                            correction="Placeholder correction from the offline provider.",
                        )
                        for what, shown, is_true in drafts
                    ],
                )
            )
        return self._result("find_beliefs", found)

    def judge_statements(
        self, exam: str, statements: list[tuple[int, str]]
    ) -> AIResult[list[StatementVerdict]]:
        verdicts = [
            StatementVerdict(
                number=number,
                # Agrees with find_beliefs, except on the "doubtful point".
                is_true="the correct option" in text,
                reason="Placeholder verdict from the offline provider.",
            )
            for number, text in statements
        ]
        return self._result("judge_statements", verdicts)
