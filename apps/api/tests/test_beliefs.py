"""The list of statements a user took the wrong way, and the checks that clear them."""

from __future__ import annotations

from datetime import timedelta

from prepmitra_core import beliefs, db
from prepmitra_core.models import Belief, Job, utcnow
from sqlalchemy import select, update
from test_practice import finished_mock


def wrong_questions(client, mock_id: str) -> list[dict]:
    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    return [q for q in questions if q["outcome"] == "wrong"]


def test_wrong_answers_become_statements_to_get_right(harness):
    client = harness.client()
    mock_id = finished_mock(harness, client)
    wrong = wrong_questions(client, mock_id)
    assert len(wrong) >= 3

    ledger = client.get("/v1/beliefs", params={"mock_id": mock_id}).json()
    assert ledger["built"] is True and ledger["building"] is False
    # The offline AI gives three statements for each wrong question. Its own check
    # disagrees with one of them, which is held and never shown.
    assert ledger["counts"]["total"] == 2 * len(wrong)
    assert ledger["counts"]["wrong"] == len(wrong)
    assert ledger["counts"]["unchecked"] == len(wrong)
    assert {i["question_number"] for i in ledger["items"]} == {q["number"] for q in wrong}
    with db.session_scope() as session:
        held = session.scalars(select(Belief).where(Belief.status == beliefs.HELD)).all()
        assert len(held) == len(wrong) and all("judged it" in b.held_reason for b in held)
        assert not {b.statement for b in held} & {i["statement"] for i in ledger["items"]}

    shown = [i for i in ledger["items"] if i["shown"] == "believed_true"]
    unsettled = [i for i in ledger["items"] if i["shown"] == "unknown"]
    # What the paper showed is laid out with its correction.
    assert all(i["is_true"] is False and i["correction"] for i in shown)
    # What it did not show keeps its answer back until the user has been asked.
    assert all(i["is_true"] is None and i["correction"] is None for i in unsettled)

    # The check: statements only, the ones held wrongly first, no answers.
    cards = client.get("/v1/beliefs/due").json()
    assert len(cards) == 2 * len(wrong)
    assert [c["id"] for c in cards[: len(wrong)]] == [i["id"] for i in shown]
    assert set(cards[0]) == {"id", "statement", "topic", "subtopic"}

    # Wrong: the correction is shown and it comes back another day.
    first = client.post(f"/v1/beliefs/{shown[0]['id']}/check", json={"answer": True}).json()
    assert first == {
        "right": False,
        "is_true": False,
        "correction": shown[0]["correction"],
        "streak": 0,
        "cleared": False,
    }
    # Right once is not cleared yet.
    second = client.post(f"/v1/beliefs/{unsettled[0]['id']}/check", json={"answer": True}).json()
    assert second["right"] is True and second["streak"] == 1 and second["cleared"] is False
    after = client.get("/v1/beliefs").json()
    assert after["counts"]["due"] == 2 * len(wrong) - 2
    assert after["counts"]["unchecked"] == len(wrong) - 1
    asked = next(i for i in after["items"] if i["id"] == unsettled[0]["id"])
    assert asked["is_true"] is True, "once asked, the answer is shown in the list"
    assert len(client.get("/v1/beliefs/due").json()) == 2 * len(wrong) - 2

    # Another user sees none of it and cannot answer it.
    other = harness.client("ravi@example.com")
    assert other.get("/v1/beliefs").json()["counts"]["total"] == 0
    assert other.get("/v1/beliefs", params={"mock_id": mock_id}).status_code == 404
    assert (
        other.post(f"/v1/beliefs/{shown[1]['id']}/check", json={"answer": False}).status_code == 404
    )

    # Deleting the mock takes its statements with it.
    assert client.delete(f"/v1/mocks/{mock_id}").status_code == 204
    with db.session_scope() as session:
        assert session.scalar(select(Belief.id)) is None


def test_right_twice_in_a_row_clears_a_statement():
    now = utcnow()
    belief = Belief(
        is_true=False, status=beliefs.ACTIVE, times_checked=0, streak=0, cleared=False, due_at=now
    )
    assert beliefs.is_due(belief, now)

    assert beliefs.record_check(belief, False, now) is True
    assert (belief.streak, belief.cleared) == (1, False)
    assert not beliefs.is_due(belief, now + timedelta(days=2)), "three days until it returns"
    assert beliefs.is_due(belief, now + timedelta(days=3))

    # A wrong answer in between starts the count again, and it returns the next day.
    assert beliefs.record_check(belief, True, now) is False
    assert (belief.streak, belief.cleared) == (0, False)
    assert beliefs.is_due(belief, now + timedelta(days=1))

    beliefs.record_check(belief, False, now)
    beliefs.record_check(belief, False, now)
    assert belief.cleared and belief.times_checked == 4
    assert not beliefs.is_due(belief, now + timedelta(days=30)), "a cleared one stays away"


def test_changing_the_key_redoes_the_statements_for_that_question(harness):
    client = harness.client()
    mock_id = finished_mock(harness, client)
    wrong = wrong_questions(client, mock_id)
    target = wrong[0]
    before = client.get("/v1/beliefs", params={"mock_id": mock_id}).json()
    assert any(i["question_number"] == target["number"] for i in before["items"])
    calls = harness.ai.calls.count("find_beliefs")

    # The key was wrong: the user's answer was right all along.
    changed = client.patch(
        f"/v1/mocks/{mock_id}/key/{target['id']}",
        json={"correct_option": target["response"]["chosen_option"]},
    )
    assert changed.status_code == 200, changed.text
    queued = client.get("/v1/beliefs", params={"mock_id": mock_id}).json()
    assert queued["building"] is True
    # The redo waits a little in case more corrections follow. Skip the wait here.
    with db.session_scope() as session:
        session.execute(update(Job).where(Job.kind == "beliefs").values(run_after=utcnow()))
    harness.work()

    after = client.get("/v1/beliefs", params={"mock_id": mock_id}).json()
    assert after["building"] is False
    assert not any(i["question_number"] == target["number"] for i in after["items"])
    assert after["counts"]["total"] == before["counts"]["total"] - 2
    # The other questions were left alone: nothing was asked of the AI again.
    assert harness.ai.calls.count("find_beliefs") == calls


def test_without_ai_there_is_no_list_and_it_says_why(harness_no_ai):
    harness = harness_no_ai
    client = harness.client()
    mock_id = finished_mock(harness, client, tagged=False)
    ledger = client.get("/v1/beliefs", params={"mock_id": mock_id}).json()
    assert ledger["built"] is False and ledger["counts"]["total"] == 0
    refused = client.post(f"/v1/mocks/{mock_id}/beliefs/build")
    assert refused.status_code == 409 and "AI is switched off" in refused.json()["detail"]
