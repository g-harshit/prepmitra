"""Build a mock's report from its stored questions, answers and key.

The report is computed when it is opened, so correcting an answer or a key
entry changes the report without rerunning the pipeline.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .models import Mock, Question, Topic
from .scoring import (
    GroupTally,
    MarkingScheme,
    QuestionResult,
    Tally,
    breakdown,
    guess_summary,
    strongest,
    tally,
    weakest,
)


def marking_scheme(mock: Mock) -> MarkingScheme:
    paper = mock.exam_paper
    return MarkingScheme(
        marks_per_question=paper.marks_per_question,
        negative_numerator=paper.negative_numerator,
        negative_denominator=paper.negative_denominator,
    )


def _topic_names(question: Question) -> tuple[str | None, str | None]:
    subtopic: Topic | None = question.topic
    if subtopic is None:
        return None, None
    parent = subtopic.parent
    return (parent.name if parent else subtopic.name), subtopic.name


def result_for(question: Question) -> QuestionResult:
    response = question.response
    key = question.key_entry
    topic, subtopic = _topic_names(question)
    answered = response is not None and response.status == "answered"
    return QuestionResult(
        number=question.number,
        chosen=response.chosen_option if answered and response else None,
        correct=key.correct_option if key else None,
        guessed=bool(response and response.guessed and answered),
        excluded=question.excluded,
        topic=topic,
        subtopic=subtopic,
        question_type=question.question_type.name if question.question_type else None,
    )


def build_results(mock: Mock) -> list[QuestionResult]:
    return [result_for(q) for q in mock.questions]


def score_mock(mock: Mock) -> Tally:
    return tally(build_results(mock), marking_scheme(mock))


def _tally_dict(value: Tally) -> dict[str, Any]:
    data = asdict(value)
    data["small_sample"] = value.small_sample
    return data


def _groups(rows: list[GroupTally]) -> list[dict[str, Any]]:
    return [{"name": row.key, **_tally_dict(row.tally)} for row in rows]


def build_report(mock: Mock) -> dict[str, Any]:
    results = build_results(mock)
    scheme = marking_scheme(mock)
    by_topic = breakdown(results, scheme, lambda r: r.topic)
    by_subtopic = breakdown(
        results, scheme, lambda r: f"{r.topic} > {r.subtopic}" if r.subtopic else None
    )
    by_type = breakdown(results, scheme, lambda r: r.question_type)
    tagged = any(r.topic for r in results)
    guesses = guess_summary(results, scheme)
    flagged_key = sum(
        1
        for q in mock.questions
        if not q.excluded
        and q.key_entry
        and q.key_entry.source == "ai"
        and q.key_entry.confidence < 0.7
    )
    return {
        "mock_id": str(mock.id),
        "key_source": mock.key_source,
        "answers_source": mock.answers_source,
        "notes": list(mock.notes or []),
        "marking": {
            "marks_per_question": round(float(scheme.marks), 2),
            "penalty_per_wrong": round(float(scheme.penalty), 2),
        },
        "summary": _tally_dict(tally(results, scheme)),
        "excluded": sum(1 for r in results if r.excluded),
        "flagged_key_answers": flagged_key,
        "tagged": tagged,
        "untagged": sum(1 for r in results if not r.excluded and not r.topic),
        "by_topic": _groups(by_topic) if tagged else [],
        "by_subtopic": _groups(by_subtopic) if tagged else [],
        "by_question_type": _groups(by_type) if tagged else [],
        "weakest": _groups(weakest(by_subtopic)) if tagged else [],
        "strongest": _groups(strongest(by_subtopic)) if tagged else [],
        "guesses": asdict(guesses),
    }


def build_trends(session: Session, user_id: Any) -> dict[str, Any]:
    """Score and topic accuracy across the user's finished mocks, oldest first."""
    mocks = list(
        session.scalars(
            select(Mock)
            .where(Mock.user_id == user_id, Mock.status == "report_ready")
            .order_by(Mock.created_at)
            # All the mocks' questions in one query, not one query per mock.
            .options(selectinload(Mock.questions))
        )
    )
    points = []
    topic_series: dict[str, list[dict[str, Any]]] = {}
    type_series: dict[str, list[dict[str, Any]]] = {}
    for mock in mocks:
        results = build_results(mock)
        scheme = marking_scheme(mock)
        summary = tally(results, scheme)
        label = mock.title or mock.created_at.date().isoformat()
        points.append(
            {
                "mock_id": str(mock.id),
                "title": label,
                "date": mock.created_at.isoformat(),
                "score": summary.score,
                "max_score": summary.max_score,
                "accuracy": summary.accuracy,
                "attempted": summary.attempted,
            }
        )
        for series, key in (
            (topic_series, lambda r: r.topic),
            (type_series, lambda r: r.question_type),
        ):
            for group in breakdown(results, scheme, key):
                if group.key == "Untagged":
                    continue
                series.setdefault(group.key, []).append(
                    {
                        "mock_id": str(mock.id),
                        "title": label,
                        "accuracy": group.tally.accuracy,
                        "marks_lost": group.tally.marks_lost,
                        "total": group.tally.total,
                    }
                )
    return {
        "mocks": points,
        "by_topic": [{"name": k, "points": v} for k, v in sorted(topic_series.items())],
        "by_question_type": [{"name": k, "points": v} for k, v in sorted(type_series.items())],
    }
