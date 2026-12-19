from prepmitra_core.scoring import (
    MarkingScheme,
    QuestionResult,
    breakdown,
    guess_summary,
    strongest,
    tally,
    weakest,
)

UPSC = MarkingScheme(marks_per_question=2, negative_numerator=1, negative_denominator=3)


def q(number, chosen, correct, **kwargs):
    return QuestionResult(number=number, chosen=chosen, correct=correct, **kwargs)


def test_outcomes():
    assert q(1, "a", "a").outcome == "correct"
    assert q(1, "b", "a").outcome == "wrong"
    assert q(1, None, "a").outcome == "skipped"
    assert q(1, "a", None).outcome == "ungraded"
    assert q(1, "a", "a", excluded=True).outcome == "excluded"


def test_upsc_marking_with_one_third_penalty():
    results = [q(1, "a", "a"), q(2, "a", "a"), q(3, "b", "a"), q(4, None, "a")]
    summary = tally(results, UPSC)
    assert summary.correct == 2
    assert summary.wrong == 1
    assert summary.skipped == 1
    assert summary.attempted == 3
    assert summary.marks_gained == 4.0
    assert summary.marks_lost == 0.67
    assert summary.score == 3.33
    assert summary.max_score == 8.0
    assert summary.accuracy == round(2 / 3, 4)


def test_full_paper_score_is_exact():
    # 60 right, 30 wrong, 10 skipped: 120 - 30 * (2/3) = 100 exactly.
    results = (
        [q(n, "a", "a") for n in range(60)]
        + [q(n, "b", "a") for n in range(60, 90)]
        + [q(n, None, "a") for n in range(90, 100)]
    )
    summary = tally(results, UPSC)
    assert summary.score == 100.0
    assert summary.max_score == 200.0


def test_excluded_and_ungraded_do_not_count_towards_marks():
    results = [q(1, "a", "a"), q(2, "b", "a", excluded=True), q(3, "a", None)]
    summary = tally(results, UPSC)
    assert summary.total == 2
    assert summary.ungraded == 1
    assert summary.score == 2.0
    assert summary.max_score == 2.0


def test_no_negative_marking():
    scheme = MarkingScheme(marks_per_question=1)
    assert tally([q(1, "b", "a"), q(2, "a", "a")], scheme).score == 1.0


def test_accuracy_is_none_when_nothing_attempted():
    assert tally([q(1, None, "a")], UPSC).accuracy is None


def test_breakdown_orders_by_marks_lost():
    results = [
        q(1, "b", "a", topic="Polity"),
        q(2, "b", "a", topic="Polity"),
        q(3, "a", "a", topic="Economy"),
        q(4, "b", "a", topic="Economy"),
        q(5, "a", "a", topic=None),
    ]
    groups = breakdown(results, UPSC, lambda r: r.topic)
    assert [g.key for g in groups] == ["Polity", "Economy", "Untagged"]
    assert groups[0].tally.marks_lost == 1.33
    assert groups[0].tally.small_sample is True


def test_weakest_and_strongest():
    results = (
        [q(n, "a", "a", topic="History") for n in range(4)]
        + [q(n, "b", "a", topic="Polity") for n in range(4, 8)]
        + [q(8, "a", "a", topic="Tiny")]
    )
    groups = breakdown(results, UPSC, lambda r: r.topic)
    assert [g.key for g in weakest(groups)] == ["Polity"]
    # "Tiny" is all correct but has too few questions to call a strength.
    assert [g.key for g in strongest(groups)] == ["History"]


def test_guess_summary():
    results = [
        q(1, "a", "a", guessed=True),
        q(2, "b", "a", guessed=True),
        q(3, "b", "a", guessed=True),
        q(4, "a", "a"),
    ]
    guesses = guess_summary(results, UPSC)
    assert (guesses.guesses, guesses.correct, guesses.wrong) == (3, 1, 2)
    assert guesses.net_marks == 0.67


UPPCS = MarkingScheme(marks_per_question=200 / 150, negative_numerator=1, negative_denominator=3)


def test_fractional_marks_stay_exact_over_a_whole_paper():
    # UPPCS GS Paper 1: 150 questions for 200 marks, so 4/3 each and 4/9 off for a wrong answer.
    assert tally([q(1, "a", "a")], UPPCS).score == 1.33
    assert tally([q(1, "b", "a")], UPPCS).score == -0.44
    # 90 right, 45 wrong, 15 blank: 120 - 20 = 100 exactly, out of 200.
    results = (
        [q(n, "a", "a") for n in range(90)]
        + [q(n, "b", "a") for n in range(90, 135)]
        + [q(n, None, "a") for n in range(135, 150)]
    )
    summary = tally(results, UPPCS)
    assert summary.score == 100.0
    assert summary.max_score == 200.0
    assert summary.marks_lost == 20.0
