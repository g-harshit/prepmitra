"""Practice tests on weak subtopics, and the shared question bank behind them."""

from __future__ import annotations

from prepmitra_core import db, practice
from prepmitra_core.devtools.sample_pdfs import build_paper
from prepmitra_core.models import BankQuestion, PracticeSet
from sqlalchemy import select


def upsc_paper(client) -> str:
    exams = {exam["exam_name"]: exam for exam in client.get("/v1/exams").json()}
    return exams["UPSC CSE Prelims"]["papers"][0]["id"]


def create_and_start(client, files: dict[str, bytes]) -> str:
    created = client.post(
        "/v1/mocks",
        json={"exam_paper_id": upsc_paper(client), "title": "Sample mock", "files": list(files)},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    for kind, data in files.items():
        target = body["uploads"][kind]
        assert client.put(target["url"], content=data, headers=target["headers"]).status_code == 204
    mock_id = body["mock"]["id"]
    assert client.post(f"/v1/mocks/{mock_id}/start").status_code == 200
    return mock_id


def status(client, mock_id: str) -> dict:
    return client.get(f"/v1/mocks/{mock_id}").json()


def finished_mock(harness, client, tagged: bool = True) -> str:
    """A mock taken all the way to its report, with topics tagged by the offline AI."""
    mock_id = create_and_start(client, {"paper": build_paper(with_answers=True, pen_marks=True)})
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/questions/confirm")
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/responses/confirm", json={"skip_undetected": True})
    harness.work()
    assert status(client, mock_id)["status"] == "report_ready"
    return mock_id


def bank(status_: str | None = None) -> list[BankQuestion]:
    with db.session_scope() as session:
        query = select(BankQuestion)
        if status_:
            query = query.where(BankQuestion.status == status_)
        rows = list(session.scalars(query))
        session.expunge_all()
        return rows


def test_a_practice_test_is_written_checked_taken_and_scored(harness):
    client = harness.client()
    mock_id = finished_mock(harness, client)

    made = client.post("/v1/practice-sets", json={"mock_id": mock_id, "size": 9})
    assert made.status_code == 201, made.text
    practice_set = made.json()
    # The bank is empty, so the test waits for the worker and shows no questions yet.
    assert practice_set["status"] == "preparing"
    assert practice_set["items"] == []
    assert sum(row["count"] for row in practice_set["plan"]) == 9
    assert all(row["count"] >= 3 for row in practice_set["plan"])
    set_id = practice_set["id"]

    # Only one test is prepared at a time for a user.
    again = client.post("/v1/practice-sets", json={"mock_id": mock_id})
    assert again.status_code == 409

    harness.work()
    ready = client.get(f"/v1/practice-sets/{set_id}").json()
    assert ready["status"] == "ready", ready
    assert ready["questions"] == 9
    planned = {row["subtopic"]: row["count"] for row in ready["plan"]}
    got: dict[str, int] = {}
    for item in ready["items"]:
        got[item["subtopic"]] = got.get(item["subtopic"], 0) + 1
        # Nothing that gives the answer away before the test is finished.
        assert item["correct_option"] is None and item["explanation"] is None
    assert got == planned

    # The offline AI gives every fifth question an answer its own check disagrees
    # with. Those are stored as held, and none of them is in the test.
    held = bank(practice.HELD)
    assert held and all(q.held_reason for q in held)
    served = {item["text"] for item in ready["items"]}
    assert not served & {q.text for q in held}
    assert "write_questions" in harness.ai.calls

    # Answer the first right, the second wrong, leave the rest.
    correct = {q.text: q.correct_option for q in bank()}
    first, second = ready["items"][0], ready["items"][1]
    wrong_option = next(k for k in "abcd" if k != correct[second["text"]])
    saved = client.put(
        f"/v1/practice-sets/{set_id}/answers",
        json={
            "answers": [
                {"item_id": first["id"], "chosen_option": correct[first["text"]]},
                {"item_id": second["id"], "chosen_option": wrong_option},
            ]
        },
    )
    assert saved.status_code == 200, saved.text

    done = client.post(f"/v1/practice-sets/{set_id}/finish").json()
    assert done["status"] == "finished"
    assert (done["correct"], done["wrong"], done["skipped"]) == (1, 1, 7)
    # UPSC marking: 2 marks, a third off for a wrong answer.
    assert done["score"] == 1.33 and done["max_score"] == 18.0
    shown = done["items"][0]
    assert shown["correct_option"] == correct[first["text"]]
    assert shown["explanation"]["summary"]
    assert len(shown["explanation"]["options"]) == 4

    # Finished means finished: answers no longer change.
    late = client.put(
        f"/v1/practice-sets/{set_id}/answers",
        json={"answers": [{"item_id": first["id"], "chosen_option": "a"}]},
    )
    assert late.status_code == 409

    # How each question was answered is kept on the question, for its level later.
    counts = {q.text: (q.times_answered, q.times_correct) for q in bank()}
    assert counts[first["text"]] == (1, 1)
    assert counts[second["text"]] == (1, 0)

    listed = client.get("/v1/practice-sets", params={"mock_id": mock_id}).json()
    assert [row["id"] for row in listed] == [set_id]


def test_the_bank_is_shared_and_nobody_gets_a_question_twice(harness):
    asha = harness.client()
    mock_id = finished_mock(harness, asha)
    first = asha.post("/v1/practice-sets", json={"mock_id": mock_id, "size": 6}).json()
    harness.work()
    first = asha.get(f"/v1/practice-sets/{first['id']}").json()
    assert first["status"] == "ready"
    asha.post(f"/v1/practice-sets/{first['id']}/finish")
    slugs = [row["subtopic_slug"] for row in first["plan"]]
    writes = harness.ai.calls.count("write_questions")

    # Another user asks for the same subtopics. The questions are already in the
    # bank, so the test is ready at once and nothing new is written.
    ravi = harness.client("ravi@example.com")
    paper = upsc_paper(ravi)
    theirs = ravi.post(
        "/v1/practice-sets", json={"exam_paper_id": paper, "subtopics": slugs, "size": 6}
    )
    assert theirs.status_code == 201, theirs.text
    theirs = theirs.json()
    assert theirs["status"] == "ready"
    assert harness.ai.calls.count("write_questions") == writes
    assert len(theirs["items"]) == 6
    assert {i["text"] for i in theirs["items"]} <= {q.text for q in bank(practice.ACTIVE)}

    # Asha asks again. She has seen those, so new ones are written for her.
    second = asha.post("/v1/practice-sets", json={"mock_id": mock_id, "size": 6}).json()
    assert second["status"] == "preparing"
    harness.work()
    second = asha.get(f"/v1/practice-sets/{second['id']}").json()
    assert second["status"] == "ready"
    assert not {i["text"] for i in second["items"]} & {i["text"] for i in first["items"]}

    # One user cannot open another's test.
    assert ravi.get(f"/v1/practice-sets/{first['id']}").status_code == 404
    assert ravi.post(f"/v1/practice-sets/{first['id']}/finish").status_code == 404


def test_a_reported_question_is_kept_out_of_new_tests(harness):
    client = harness.client()
    mock_id = finished_mock(harness, client)
    made = client.post("/v1/practice-sets", json={"mock_id": mock_id, "size": 6}).json()
    harness.work()
    set_id = made["id"]
    ready = client.get(f"/v1/practice-sets/{set_id}").json()
    item = ready["items"][0]

    early = client.post(f"/v1/practice-sets/{set_id}/items/{item['id']}/report", json={})
    assert early.status_code == 409, "the answer is not shown yet, so there is nothing to report"

    client.post(f"/v1/practice-sets/{set_id}/finish")
    reported = client.post(
        f"/v1/practice-sets/{set_id}/items/{item['id']}/report",
        json={"note": "Two options are correct."},
    )
    assert reported.status_code == 201
    after = client.get(f"/v1/practice-sets/{set_id}").json()
    assert after["items"][0]["reported"] is True

    held = {q.text: q.held_reason for q in bank(practice.HELD)}
    assert "Two options are correct." in held[item["text"]]

    # Another user asking for the same subtopics never sees it.
    other = harness.client("ravi@example.com")
    paper = upsc_paper(other)
    slugs = [row["subtopic_slug"] for row in ready["plan"]]
    theirs = other.post(
        "/v1/practice-sets", json={"exam_paper_id": paper, "subtopics": slugs, "size": 6}
    ).json()
    harness.work()
    theirs = other.get(f"/v1/practice-sets/{theirs['id']}").json()
    assert theirs["status"] == "ready"
    assert item["text"] not in {i["text"] for i in theirs["items"]}


def test_without_ai_a_test_needs_questions_already_in_the_bank(harness_no_ai):
    harness = harness_no_ai
    client = harness.client()
    paper = upsc_paper(client)
    body = {"exam_paper_id": paper, "subtopics": ["physical_geography"], "size": 6}

    empty = client.post("/v1/practice-sets", json=body)
    assert empty.status_code == 409
    assert "AI is switched off" in empty.json()["detail"]
    with db.session_scope() as session:
        assert session.scalar(select(PracticeSet.id)) is None, "nothing is left behind"

    wrong_exam = client.post("/v1/practice-sets", json={**body, "subtopics": ["no_such_topic"]})
    assert wrong_exam.status_code == 409

    # With five questions in the bank the test is made, shorter than asked, and says so.
    with db.session_scope() as session:
        for n in range(5):
            text = f"Stored question {n} about landforms and rivers."
            session.add(
                BankQuestion(
                    topic_slug="geography",
                    subtopic_slug="physical_geography",
                    exam_slug="upsc-cse-prelims-gs1",
                    difficulty="medium",
                    text=text,
                    options={k: f"Option {k}" for k in "abcd"},
                    correct_option="b",
                    explanation={"summary": "Because.", "options": []},
                    fingerprint=practice.fingerprint(text),
                )
            )
    made = client.post("/v1/practice-sets", json=body)
    assert made.status_code == 201, made.text
    made = made.json()
    assert made["status"] == "ready" and made["questions"] == 5
    assert "shorter than planned" in made["notes"][0]


def test_questions_are_split_by_marks_missed_and_levels_follow_results():
    assert practice.share(15, [6.0, 3.0, 1.0], 3) == [7, 5, 3]
    assert practice.share(9, [1.0, 1.0, 1.0], 3) == [3, 3, 3]
    assert sum(practice.share(16, [5.0, 4.0, 4.0, 1.0], 3)) == 16

    assert practice.level_for(None) == "easy"
    assert practice.level_for(0.2) == "easy"
    assert practice.level_for(0.5) == "medium"
    assert practice.level_for(0.9) == "hard"

    # A question's level is the one it was written at until enough people have
    # answered it, then it follows how they did.
    question = BankQuestion(difficulty="easy", times_answered=5, times_correct=0)
    assert practice.effective_difficulty(question) == "easy"
    question.times_answered, question.times_correct = 40, 8
    assert practice.effective_difficulty(question) == "hard"
    question.times_correct = 36
    assert practice.effective_difficulty(question) == "easy"

    assert practice.fingerprint("Which river?  ") == practice.fingerprint("which RIVER")
