"""Scoring and breakdowns. Plain arithmetic, no AI and no database."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from fractions import Fraction

# Outcomes of one question.
CORRECT = "correct"
WRONG = "wrong"
SKIPPED = "skipped"
UNGRADED = "ungraded"  # no answer key for this question
EXCLUDED = "excluded"  # dropped by the user

# Fewer questions than this in a group is too few to call a pattern.
SMALL_SAMPLE = 3


@dataclass(frozen=True)
class MarkingScheme:
    marks_per_question: float
    negative_numerator: int = 0
    negative_denominator: int = 1

    @property
    def marks(self) -> Fraction:
        # 1.3333... becomes exactly 4/3, so totals over a whole paper come out exact.
        return Fraction(self.marks_per_question).limit_denominator(1000)

    @property
    def penalty(self) -> Fraction:
        """Marks deducted for one wrong answer."""
        if self.negative_numerator == 0:
            return Fraction(0)
        return self.marks * Fraction(self.negative_numerator, self.negative_denominator)


@dataclass(frozen=True)
class QuestionResult:
    number: int
    chosen: str | None  # option key, or None when skipped
    correct: str | None  # option key, or None when there is no key
    guessed: bool = False
    excluded: bool = False
    topic: str | None = None
    subtopic: str | None = None
    question_type: str | None = None

    @property
    def outcome(self) -> str:
        if self.excluded:
            return EXCLUDED
        if self.correct is None:
            return UNGRADED
        if self.chosen is None:
            return SKIPPED
        return CORRECT if self.chosen == self.correct else WRONG


@dataclass(frozen=True)
class Tally:
    """Counts and marks for a set of questions."""

    total: int
    attempted: int
    correct: int
    wrong: int
    skipped: int
    ungraded: int
    marks_gained: float
    marks_lost: float
    score: float
    max_score: float
    accuracy: float | None  # correct / attempted, None when nothing was attempted

    @property
    def small_sample(self) -> bool:
        return self.total < SMALL_SAMPLE


def _round(value: Fraction) -> float:
    return round(float(value), 2)


def max_score_for(graded: int, scheme: MarkingScheme) -> float:
    """The most that can be scored on ``graded`` questions: those kept and with a key."""
    return _round(scheme.marks * graded)


def tally(results: Iterable[QuestionResult], scheme: MarkingScheme) -> Tally:
    counts: dict[str, int] = defaultdict(int)
    for result in results:
        counts[result.outcome] += 1
    correct, wrong = counts[CORRECT], counts[WRONG]
    skipped, ungraded = counts[SKIPPED], counts[UNGRADED]
    total = correct + wrong + skipped + ungraded
    attempted = correct + wrong
    gained = scheme.marks * correct
    lost = scheme.penalty * wrong
    return Tally(
        total=total,
        attempted=attempted,
        correct=correct,
        wrong=wrong,
        skipped=skipped,
        ungraded=ungraded,
        marks_gained=_round(gained),
        marks_lost=_round(lost),
        score=_round(gained - lost),
        max_score=max_score_for(correct + wrong + skipped, scheme),
        accuracy=round(correct / attempted, 4) if attempted else None,
    )


@dataclass(frozen=True)
class GroupTally:
    key: str
    tally: Tally


def breakdown(
    results: Iterable[QuestionResult],
    scheme: MarkingScheme,
    key: Callable[[QuestionResult], str | None],
    missing_label: str = "Untagged",
) -> list[GroupTally]:
    """Tally questions grouped by ``key``, worst group (most marks lost) first."""
    groups: dict[str, list[QuestionResult]] = defaultdict(list)
    for result in results:
        if result.excluded:
            continue
        groups[key(result) or missing_label].append(result)
    rows = [GroupTally(key=name, tally=tally(items, scheme)) for name, items in groups.items()]
    rows.sort(key=lambda row: (-row.tally.marks_lost, -row.tally.wrong, row.key))
    return rows


@dataclass(frozen=True)
class GuessSummary:
    guesses: int
    correct: int
    wrong: int
    net_marks: float


def guess_summary(results: Iterable[QuestionResult], scheme: MarkingScheme) -> GuessSummary:
    """Net marks gained or lost on the answers the user marked as guesses."""
    guessed = [r for r in results if r.guessed and r.outcome in (CORRECT, WRONG)]
    right = sum(1 for r in guessed if r.outcome == CORRECT)
    wrong = len(guessed) - right
    net = scheme.marks * right - scheme.penalty * wrong
    return GuessSummary(guesses=len(guessed), correct=right, wrong=wrong, net_marks=_round(net))


def weakest(groups: list[GroupTally], limit: int = 3) -> list[GroupTally]:
    """Groups that cost the most marks, ignoring those that lost nothing."""
    return [g for g in groups if g.tally.marks_lost > 0][:limit]


def strongest(groups: list[GroupTally], limit: int = 3) -> list[GroupTally]:
    """Groups answered best, among those with enough questions to judge."""
    rated = [
        g
        for g in groups
        if g.tally.accuracy is not None and not g.tally.small_sample and g.tally.attempted > 0
    ]
    rated.sort(key=lambda g: (-(g.tally.accuracy or 0), -g.tally.correct, g.key))
    return [g for g in rated if (g.tally.accuracy or 0) >= 0.7][:limit]
