"""End-to-end tests: the API plus the pipeline, on generated sample papers."""

from __future__ import annotations

from prepmitra_core.devtools.sample_pdfs import (
    SAMPLE_QUESTIONS,
    build_answer_key,
    build_paper,
    build_response_sheet,
)

ANSWERS = {q.number: q.answer for q in SAMPLE_QUESTIONS}
CHOSEN = {q.number: q.chosen for q in SAMPLE_QUESTIONS}


def paper_id(client) -> str:
    exams = {exam["exam_name"]: exam for exam in client.get("/v1/exams").json()}
    paper = exams["UPSC CSE Prelims"]["papers"][0]
    assert paper["penalty_per_wrong"] == 0.67
    return paper["id"]


def create_and_start(client, files: dict[str, bytes], title: str = "Sample mock") -> str:
    created = client.post(
        "/v1/mocks",
        json={"exam_paper_id": paper_id(client), "title": title, "files": list(files)},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    for kind, data in files.items():
        target = body["uploads"][kind]
        uploaded = client.put(target["url"], content=data, headers=target["headers"])
        assert uploaded.status_code == 204, uploaded.text
    mock_id = body["mock"]["id"]
    started = client.post(f"/v1/mocks/{mock_id}/start")
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "extracting"
    return mock_id


def status(client, mock_id: str) -> dict:
    return client.get(f"/v1/mocks/{mock_id}").json()


def test_requires_sign_in(harness):
    anonymous = harness.anonymous()
    assert anonymous.get("/v1/mocks").status_code == 401
    assert anonymous.get("/v1/exams").status_code == 401
    assert anonymous.get("/v1/config").json()["dev_login"] is True


def test_full_flow_with_key_and_response_sheet(harness):
    client = harness.client()
    mock_id = create_and_start(
        client,
        {
            "paper": build_paper(),
            "answer_key": build_answer_key(),
            "response_sheet": build_response_sheet(),
        },
    )

    # Stage 1: questions are extracted, then wait for the user's check.
    harness.work()
    mock = status(client, mock_id)
    assert mock["status"] == "questions_ready"
    assert mock["counts"]["questions"] == 12
    assert mock["counts"]["low_confidence_questions"] == 0
    assert any("12 questions were found" in note for note in mock["notes"])

    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    assert [q["number"] for q in questions] == list(range(1, 13))
    assert questions[1]["options"]["c"]["en"] == "Narmada"
    assert questions[0]["key"] is None, "the key must stay hidden until the report"

    # The user fixes one question's wording.
    fixed = client.patch(
        f"/v1/mocks/{mock_id}/questions/{questions[1]['id']}",
        json={"text_en": "Which one of these rivers flows through a rift valley?"},
    )
    assert fixed.status_code == 200
    assert fixed.json()["source"] == "user"

    # Stage 2: answers come from the response sheet.
    assert client.post(f"/v1/mocks/{mock_id}/questions/confirm").status_code == 200
    harness.work()
    mock = status(client, mock_id)
    assert mock["status"] == "answers_ready"
    assert mock["answers_source"] == "response_sheet"
    assert mock["counts"]["not_detected"] == 0

    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    for q in questions:
        expected = CHOSEN[q["number"]]
        assert q["response"]["chosen_option"] == expected
        assert q["response"]["status"] == ("answered" if expected else "skipped")

    # The user marks one answer as a guess, then confirms.
    q4 = next(q for q in questions if q["number"] == 4)
    saved = client.put(
        f"/v1/mocks/{mock_id}/responses",
        json={
            "responses": [
                {
                    "question_id": q4["id"],
                    "status": "answered",
                    "chosen_option": "a",
                    "guessed": True,
                }
            ]
        },
    )
    assert saved.status_code == 200, saved.text
    confirmed = client.post(f"/v1/mocks/{mock_id}/responses/confirm", json={})
    assert confirmed.status_code == 200, confirmed.text

    # Stage 3: report.
    harness.work()
    mock = status(client, mock_id)
    assert mock["status"] == "report_ready"
    assert mock["key_source"] == "uploaded"
    # 6 correct, 4 wrong, 2 skipped: 12 - 4 * (2/3) = 9.33
    assert mock["score"] == 9.33
    assert mock["max_score"] == 24.0

    report = client.get(f"/v1/mocks/{mock_id}/report").json()
    summary = report["summary"]
    assert (summary["correct"], summary["wrong"], summary["skipped"]) == (6, 4, 2)
    assert summary["marks_lost"] == 2.67
    assert report["guesses"] == {"guesses": 1, "correct": 1, "wrong": 0, "net_marks": 2.0}
    assert report["tagged"] is True
    type_names = {row["name"] for row in report["by_question_type"]}
    assert {"Direct", "Statement-based", "How many of the above"} <= type_names
    assert sum(row["total"] for row in report["by_topic"]) == 12

    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    outcomes = {q["number"]: q["outcome"] for q in questions}
    assert outcomes[1] == "correct" and outcomes[2] == "wrong" and outcomes[5] == "skipped"
    assert all(q["key"]["correct_option"] == ANSWERS[q["number"]] for q in questions)
    # Explanations were written in the background for wrong and guessed answers only.
    explained = {q["number"] for q in questions if q["has_explanation"]}
    assert explained == {2, 3, 4, 7, 11}

    # Trends and history.
    assert len(client.get("/v1/mocks").json()) == 1
    trends = client.get("/v1/trends").json()
    assert trends["mocks"][0]["score"] == 9.33


def test_tick_marks_and_ai_key(harness):
    client = harness.client()
    mock_id = create_and_start(client, {"paper": build_paper(mark_chosen=True)})
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/questions/confirm")
    harness.work()

    mock = status(client, mock_id)
    assert mock["status"] == "answers_ready"
    assert mock["answers_source"] == "tick_marks"
    assert mock["counts"]["not_detected"] == 2  # questions 5 and 12 have no mark

    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    for q in questions:
        expected = CHOSEN[q["number"]]
        if expected:
            assert q["response"]["chosen_option"] == expected
            assert q["response"]["capture_source"] == "annotation"
        else:
            assert q["response"]["status"] == "not_detected"

    # Unanswered questions block confirmation until the user decides.
    blocked = client.post(f"/v1/mocks/{mock_id}/responses/confirm", json={})
    assert blocked.status_code == 422
    assert "2 questions have no answer yet" in blocked.json()["detail"]
    ok = client.post(f"/v1/mocks/{mock_id}/responses/confirm", json={"skip_undetected": True})
    assert ok.status_code == 200

    harness.work()
    mock = status(client, mock_id)
    assert mock["status"] == "report_ready"
    assert mock["key_source"] == "ai"
    # Each batch was answered twice so that agreement can be measured.
    assert harness.ai.calls.count("answer_questions") == 4

    # Overriding an AI answer is recorded and changes the score.
    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    q2 = next(q for q in questions if q["number"] == 2)
    assert q2["key"]["source"] == "ai"
    before = mock["score"]
    new_option = "a" if q2["key"]["correct_option"] != "a" else "b"
    changed = client.patch(
        f"/v1/mocks/{mock_id}/key/{q2['id']}", json={"correct_option": new_option}
    )
    assert changed.status_code == 200
    assert changed.json()["key"]["user_override"] is True
    mock = status(client, mock_id)
    assert mock["key_source"] == "ai_edited"
    assert mock["score"] != before


def test_manual_flow_without_ai(harness_no_ai):
    harness = harness_no_ai
    client = harness.client()
    mock_id = create_and_start(client, {"paper": build_paper()})
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/questions/confirm")
    harness.work()

    mock = status(client, mock_id)
    assert mock["answers_source"] == "manual"
    assert mock["counts"]["not_detected"] == 12  # an empty grid, not an error

    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    grid = [
        {
            "question_id": q["id"],
            "status": "answered" if CHOSEN[q["number"]] else "skipped",
            "chosen_option": CHOSEN[q["number"]],
        }
        for q in questions
    ]
    assert client.put(f"/v1/mocks/{mock_id}/responses", json={"responses": grid}).status_code == 200
    assert client.post(f"/v1/mocks/{mock_id}/responses/confirm", json={}).status_code == 200
    harness.work()

    mock = status(client, mock_id)
    assert mock["status"] == "report_ready"
    assert mock["key_source"] == "none"
    report = client.get(f"/v1/mocks/{mock_id}/report").json()
    assert report["summary"]["ungraded"] == 12
    assert report["tagged"] is False

    # The user enters the key by hand.
    for q in questions:
        client.patch(
            f"/v1/mocks/{mock_id}/key/{q['id']}", json={"correct_option": ANSWERS[q["number"]]}
        )
    mock = status(client, mock_id)
    assert mock["key_source"] == "manual"
    assert mock["score"] == 9.33

    # Explanations need AI.
    response = client.get(f"/v1/questions/{questions[0]['id']}/explanation")
    assert response.status_code == 503


def test_explanations_practice_and_feedback(harness):
    client = harness.client()
    mock_id = create_and_start(client, {"paper": build_paper(), "answer_key": build_answer_key()})
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/questions/confirm")
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/responses/confirm", json={"skip_undetected": True})
    harness.work()
    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    q1 = questions[0]

    english = client.get(f"/v1/questions/{q1['id']}/explanation").json()
    assert english["language"] == "english"
    assert english["correct_option"] == "b"
    assert [o["key"] for o in english["options"]] == ["a", "b", "c", "d"]
    assert [o["is_correct"] for o in english["options"]] == [False, True, False, False]

    # The user switches to Hinglish. A separate version is stored.
    assert client.patch("/v1/me", json={"explanation_language": "hinglish"}).status_code == 200
    hinglish = client.get(f"/v1/questions/{q1['id']}/explanation").json()
    assert hinglish["language"] == "hinglish"
    calls_before = harness.ai.calls.count("explain")
    client.get(f"/v1/questions/{q1['id']}/explanation")
    assert harness.ai.calls.count("explain") == calls_before, "a stored explanation is reused"

    practice = client.post(f"/v1/questions/{q1['id']}/practice").json()
    assert len(practice) == 3
    assert all(item["attempt"] is None for item in practice)
    assert "correct_option" not in practice[0]
    attempt = client.post(
        f"/v1/practice/{practice[0]['id']}/attempts", json={"chosen_option": "a"}
    ).json()
    assert attempt["correct"] is True
    again = client.post(f"/v1/questions/{q1['id']}/practice").json()
    assert again[0]["attempt"]["chosen_option"] == "a"
    assert harness.ai.calls.count("practice_questions") == 1, "practice questions are reused"

    feedback = client.post(
        "/v1/feedback", json={"question_id": q1["id"], "kind": "wrong_key", "note": "Check this"}
    )
    assert feedback.status_code == 201


def test_one_user_cannot_reach_another_users_mock(harness):
    owner = harness.client("owner@example.com")
    mock_id = create_and_start(owner, {"paper": build_paper(), "answer_key": build_answer_key()})
    harness.work()
    question_id = owner.get(f"/v1/mocks/{mock_id}/questions").json()[0]["id"]

    other = harness.client("other@example.com")
    assert other.get("/v1/mocks").json() == []
    assert other.get(f"/v1/mocks/{mock_id}").status_code == 404
    assert other.get(f"/v1/mocks/{mock_id}/questions").status_code == 404
    assert other.get(f"/v1/mocks/{mock_id}/report").status_code == 404
    assert other.delete(f"/v1/mocks/{mock_id}").status_code == 404
    assert other.post(f"/v1/mocks/{mock_id}/questions/confirm").status_code == 404
    assert other.get(f"/v1/questions/{question_id}/explanation").status_code == 404
    assert (
        other.patch(
            f"/v1/mocks/{mock_id}/questions/{question_id}", json={"excluded": True}
        ).status_code
        == 404
    )
    assert owner.get(f"/v1/mocks/{mock_id}").status_code == 200


def test_delete_removes_files_and_rows(harness):
    client = harness.client()
    mock_id = create_and_start(client, {"paper": build_paper(), "answer_key": build_answer_key()})
    harness.work()
    stored = list(harness.settings.local_storage_path.rglob("*.pdf"))
    assert len(stored) == 2
    assert client.delete(f"/v1/mocks/{mock_id}").status_code == 204
    assert list(harness.settings.local_storage_path.rglob("*.pdf")) == []
    assert client.get(f"/v1/mocks/{mock_id}").status_code == 404
    assert client.get("/v1/mocks").json() == []


def test_a_file_that_is_not_a_pdf_fails_with_a_reason(harness):
    client = harness.client()
    mock_id = create_and_start(client, {"paper": b"this is plain text, not a pdf"})
    harness.work()
    mock = status(client, mock_id)
    assert mock["status"] == "failed"
    assert "could not be read" in mock["failure_reason"]


def test_upload_links_are_signed(harness):
    client = harness.client()
    created = client.post(
        "/v1/mocks", json={"exam_paper_id": paper_id(client), "files": ["paper"]}
    ).json()
    url = created["uploads"]["paper"]["url"]
    tampered = url.replace("paper.pdf", "answer_key.pdf")
    assert client.put(tampered, content=b"%PDF-1.4").status_code == 403
    assert client.put(url.split("?")[0] + "?exp=1&sig=bad", content=b"%PDF-1.4").status_code == 403
    # Starting before the paper is uploaded is refused.
    assert client.post(f"/v1/mocks/{created['mock']['id']}/start").status_code == 422


def test_only_one_mock_is_processed_at_a_time(harness):
    client = harness.client()
    create_and_start(client, {"paper": build_paper()})
    second = client.post("/v1/mocks", json={"exam_paper_id": paper_id(client), "files": ["paper"]})
    assert second.status_code == 409


def test_excluding_a_question_changes_the_score(harness):
    client = harness.client()
    mock_id = create_and_start(
        client,
        {
            "paper": build_paper(),
            "answer_key": build_answer_key(),
            "response_sheet": build_response_sheet(),
        },
    )
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/questions/confirm")
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/responses/confirm", json={})
    harness.work()
    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    q2 = next(q for q in questions if q["number"] == 2)  # a wrong answer
    client.patch(f"/v1/mocks/{mock_id}/questions/{q2['id']}", json={"excluded": True})
    mock = status(client, mock_id)
    # 6 correct, 3 wrong: 12 - 3 * (2/3) = 10
    assert mock["score"] == 10.0
    assert mock["counts"]["excluded"] == 1


def test_exam_request_is_recorded(harness):
    client = harness.client()
    assert client.post("/v1/exam-requests", json={"exam_name": "SSC CGL"}).status_code == 201


def test_uppcs_prelims_is_offered_with_its_marking(harness):
    client = harness.client()
    exams = {exam["exam_name"]: exam for exam in client.get("/v1/exams").json()}
    assert set(exams) == {"UPPCS Prelims", "UPSC CSE Prelims"}
    paper = exams["UPPCS Prelims"]["papers"][0]
    assert paper["paper_name"] == "GS Paper 1"
    assert paper["question_count"] == 150
    assert (paper["marks_per_question"], paper["penalty_per_wrong"]) == (1.33, 0.44)

    # The sample paper scored under UPPCS rules: 6 right, 4 wrong.
    created = client.post(
        "/v1/mocks",
        json={"exam_paper_id": paper["id"], "files": ["paper", "answer_key", "response_sheet"]},
    ).json()
    files = {
        "paper": build_paper(),
        "answer_key": build_answer_key(),
        "response_sheet": build_response_sheet(),
    }
    for kind, data in files.items():
        target = created["uploads"][kind]
        assert client.put(target["url"], content=data, headers=target["headers"]).status_code == 204
    mock_id = created["mock"]["id"]
    client.post(f"/v1/mocks/{mock_id}/start")
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/questions/confirm")
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/responses/confirm", json={})
    harness.work()

    mock = status(client, mock_id)
    assert mock["status"] == "report_ready"
    # 6 * 4/3 - 4 * 4/9 = 8 - 1.78 = 6.22, out of 12 * 4/3 = 16
    assert (mock["score"], mock["max_score"]) == (6.22, 16.0)
    report = client.get(f"/v1/mocks/{mock_id}/report").json()
    assert report["marking"] == {"marks_per_question": 1.33, "penalty_per_wrong": 0.44}
    assert any("150" in note for note in mock["notes"])
    type_names = {row["name"] for row in report["by_question_type"]}
    assert type_names <= {
        "Direct",
        "Statement-based",
        "Assertion and reason",
        "Match the lists",
        "Correctly matched pairs",
        "Arrange in order",
        "How many of the above",
        "Untagged",
    }


def test_answer_key_printed_in_the_paper_is_used(harness):
    client = harness.client()
    mock_id = create_and_start(
        client,
        {"paper": build_paper(with_answers=True), "response_sheet": build_response_sheet()},
    )
    harness.work()
    assert status(client, mock_id)["counts"]["questions"] == 12
    client.post(f"/v1/mocks/{mock_id}/questions/confirm")
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/responses/confirm", json={})
    harness.work()

    mock = status(client, mock_id)
    assert mock["status"] == "report_ready"
    assert mock["key_source"] == "paper"
    assert mock["score"] == 9.33
    assert any("printed at the end of the paper" in note for note in mock["notes"])
    # The key came from the paper, so AI was never asked to answer the questions.
    assert "answer_questions" not in harness.ai.calls


def test_a_paper_can_be_read_again_before_the_questions_are_confirmed(harness):
    client = harness.client()
    mock_id = create_and_start(client, {"paper": build_paper()})
    harness.work()
    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    client.patch(f"/v1/mocks/{mock_id}/questions/{questions[0]['id']}", json={"excluded": True})

    again = client.post(f"/v1/mocks/{mock_id}/start")
    assert again.status_code == 200 and again.json()["status"] == "extracting"
    harness.work()
    mock = status(client, mock_id)
    assert mock["status"] == "questions_ready"
    assert mock["counts"] == {**mock["counts"], "questions": 12, "excluded": 0}

    # Once the questions are confirmed, the paper can no longer be read again.
    client.post(f"/v1/mocks/{mock_id}/questions/confirm")
    assert client.post(f"/v1/mocks/{mock_id}/start").status_code == 409


def test_openai_without_a_key_runs_with_ai_off_and_says_why(tmp_path):
    from fastapi.testclient import TestClient
    from prepmitra_api.main import create_app
    from prepmitra_core import db
    from prepmitra_core.models import Base
    from prepmitra_core.settings import Settings

    settings = Settings(
        _env_file=None,
        database_url="sqlite://",
        storage_backend="local",
        local_storage_dir=str(tmp_path / "storage"),
        ai_provider="openai",
        openai_api_key="",
    )
    Base.metadata.create_all(db.configure(settings.database_url))
    config = TestClient(create_app(settings, configure_db=False)).get("/v1/config").json()
    assert config["ai_enabled"] is False
    assert config["ai_provider"] == "openai"
    assert "OPENAI_API_KEY" in config["ai_note"]


def test_pen_marks_drawn_on_the_paper_are_read_without_ai(harness_no_ai):
    harness = harness_no_ai
    client = harness.client()
    mock_id = create_and_start(client, {"paper": build_paper(pen_marks=True, with_answers=True)})
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/questions/confirm")
    harness.work()

    mock = status(client, mock_id)
    assert mock["answers_source"] == "tick_marks"
    assert mock["counts"]["not_detected"] == 2  # questions 5 and 12 were left blank
    assert any("Marks in red" in note for note in mock["notes"])
    for q in client.get(f"/v1/mocks/{mock_id}/questions").json():
        expected = CHOSEN[q["number"]]
        if expected:
            assert (q["response"]["chosen_option"], q["response"]["capture_source"]) == (
                expected,
                "pen_mark",
            )

    client.post(f"/v1/mocks/{mock_id}/responses/confirm", json={"skip_undetected": True})
    harness.work()
    mock = status(client, mock_id)
    assert (mock["status"], mock["key_source"], mock["score"]) == ("report_ready", "paper", 9.33)


def test_marks_can_be_read_again_from_the_answer_sheet(harness_no_ai):
    harness = harness_no_ai
    client = harness.client()
    mock_id = create_and_start(client, {"paper": build_paper(pen_marks=True)})
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/questions/confirm")
    harness.work()
    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    q1 = questions[0]
    # The user changes an answer by hand, then asks for the marks to be read again.
    client.put(
        f"/v1/mocks/{mock_id}/responses",
        json={"responses": [{"question_id": q1["id"], "status": "answered", "chosen_option": "d"}]},
    )
    again = client.post(f"/v1/mocks/{mock_id}/responses/reread")
    assert again.status_code == 200 and again.json()["status"] == "capturing_answers"
    harness.work()
    assert status(client, mock_id)["status"] == "answers_ready"
    q1 = client.get(f"/v1/mocks/{mock_id}/questions").json()[0]
    assert q1["response"]["chosen_option"] == CHOSEN[1]


def test_analysis_can_be_run_later_on_a_mock_scored_without_ai(harness_no_ai):
    """A mock scored with AI off gets its topic analysis later, without a new upload."""
    from prepmitra_ai.fake import FakeProvider

    harness = harness_no_ai
    client = harness.client()
    mock_id = create_and_start(
        client, {"paper": build_paper(with_answers=True, pen_marks=True)}, title="Scored first"
    )
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/questions/confirm")
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/responses/confirm", json={"skip_undetected": True})
    harness.work()
    before = status(client, mock_id)
    report = client.get(f"/v1/mocks/{mock_id}/report").json()
    assert before["status"] == "report_ready"
    assert report["tagged"] is False and report["untagged"] == before["counts"]["questions"]

    # With AI off there is nothing to run, and the report is left alone.
    refused = client.post(f"/v1/mocks/{mock_id}/analysis/run")
    assert refused.status_code == 409 and "AI is switched off" in refused.json()["detail"]
    assert status(client, mock_id)["status"] == "report_ready"

    # AI is switched on (a key was added and the app restarted).
    harness.ai = FakeProvider()
    harness.app.state.ai = harness.ai
    started = client.post(f"/v1/mocks/{mock_id}/analysis/run")
    assert started.status_code == 200 and started.json()["status"] == "analyzing"
    harness.work()

    after = status(client, mock_id)
    report = client.get(f"/v1/mocks/{mock_id}/report").json()
    assert after["status"] == "report_ready" and after["score"] == before["score"]
    assert report["tagged"] is True and report["untagged"] == 0
    assert report["by_topic"] and report["by_question_type"]
    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    wrong = [q for q in questions if q["outcome"] == "wrong"]
    assert wrong and all(q["has_explanation"] for q in wrong)

    # Running it again asks the model about nothing: every question is already sorted.
    calls = len(harness.ai.calls)
    client.post(f"/v1/mocks/{mock_id}/analysis/run")
    harness.work()
    assert status(client, mock_id)["status"] == "report_ready"
    assert "tag_questions" not in harness.ai.calls[calls:]


def test_the_worker_can_run_inside_the_api(tmp_path):
    """With EMBEDDED_WORKER on, queued jobs are run by the API process itself."""
    import time

    from conftest import Harness

    harness = Harness(tmp_path, ai_provider="fake", embedded_worker=True)
    with harness.client() as client:  # entering the context starts the app, and the worker
        mock_id = create_and_start(client, {"paper": build_paper()}, title="No separate worker")
        deadline = time.time() + 30
        while status(client, mock_id)["status"] != "questions_ready":
            assert time.time() < deadline, status(client, mock_id)
            time.sleep(0.2)
    assert harness.work() == 0  # nothing was left for a separate worker


def test_a_job_interrupted_by_a_restart_is_picked_up_again(harness):
    """A worker that dies mid-job leaves the job marked running. The next start requeues it."""
    from prepmitra_core import db, jobs
    from prepmitra_core.models import Job
    from prepmitra_core.pipeline.runner import INTERRUPTED, recover_interrupted
    from sqlalchemy import select

    client = harness.client()
    mock_id = create_and_start(client, {"paper": build_paper()}, title="Interrupted")

    # The worker claims the job, then the server is restarted before it finishes.
    with db.session_scope() as session:
        assert jobs.claim_next(session) is not None
    assert harness.work() == 0  # nothing is due: the only job is stuck as "running"
    assert status(client, mock_id)["status"] == "extracting"

    assert recover_interrupted() == 1
    harness.work()
    assert status(client, mock_id)["status"] == "questions_ready"

    # A job that has been interrupted on every attempt stops, and the user is told.
    second = create_and_start(client, {"paper": build_paper()}, title="Keeps dying")
    with db.session_scope() as session:
        job = jobs.claim_next(session)
        job.attempts = job.max_attempts
    assert recover_interrupted() == 1
    failed = status(client, second)
    assert failed["status"] == "failed" and failed["failure_reason"] == INTERRUPTED
    with db.session_scope() as session:
        kinds = session.scalars(select(Job.status).where(Job.status == jobs.RUNNING)).all()
    assert kinds == []


def test_keep_awake_hours_can_run_past_midnight():
    from datetime import UTC, datetime

    from prepmitra_api.keep_awake import within_hours

    def at(hour: int, minute: int = 0) -> datetime:  # India time, given as UTC
        return datetime(2026, 12, 27, hour, minute, tzinfo=UTC)

    india = "+05:30"
    assert within_hours(at(8, 30), "14:00-01:00", india)  # 2:00 pm
    assert within_hours(at(18, 0), "14:00-01:00", india)  # 11:30 pm
    assert within_hours(at(19, 29), "14:00-01:00", india)  # 12:59 am
    assert not within_hours(at(19, 30), "14:00-01:00", india)  # 1:00 am
    assert not within_hours(at(8, 29), "14:00-01:00", india)  # 1:59 pm
    assert not within_hours(at(2, 0), "14:00-01:00", india)  # 7:30 am
    assert within_hours(at(4, 0), "09:00-18:00", india) and not within_hours(
        at(13, 0), "09:00-18:00", india
    )
    # The same start and end means all day.
    assert all(within_hours(at(hour), "00:00-00:00", india) for hour in range(24))


def test_pages_do_not_query_the_database_once_per_question(harness):
    """The mock list once made hundreds of queries per mock, one for each question's answer."""
    from prepmitra_core import db
    from sqlalchemy import event

    client = harness.client()
    finished = create_and_start(
        client, {"paper": build_paper(with_answers=True, pen_marks=True)}, title="Finished"
    )
    harness.work()
    client.post(f"/v1/mocks/{finished}/questions/confirm")
    harness.work()
    client.post(f"/v1/mocks/{finished}/responses/confirm", json={"skip_undetected": True})
    harness.work()
    assert status(client, finished)["status"] == "report_ready"
    create_and_start(client, {"paper": build_paper()}, title="Still being checked")
    harness.work()

    queries = []
    engine = db.get_engine()
    listener = lambda *args: queries.append(args[2])  # noqa: E731
    event.listen(engine, "before_cursor_execute", listener)
    try:
        counts = {}
        for path in ("/v1/mocks", f"/v1/mocks/{finished}", f"/v1/mocks/{finished}/questions"):
            queries.clear()
            assert client.get(path).status_code == 200
            counts[path] = len(queries)
    finally:
        event.remove(engine, "before_cursor_execute", listener)

    # A fixed handful each, however many questions the mocks hold.
    assert counts["/v1/mocks"] <= 5, counts
    assert counts[f"/v1/mocks/{finished}"] <= 5, counts
    assert counts[f"/v1/mocks/{finished}/questions"] <= 10, counts


def test_saving_the_answer_sheet_is_a_handful_of_queries(harness):
    """Each query is a round trip to the hosted database, so their number is the wait."""
    from prepmitra_core import db
    from sqlalchemy import event

    client = harness.client()
    mock_id = create_and_start(client, {"paper": build_paper(with_answers=True, pen_marks=True)})
    harness.work()
    client.post(f"/v1/mocks/{mock_id}/questions/confirm")
    harness.work()
    questions = client.get(f"/v1/mocks/{mock_id}/questions").json()
    assert len(questions) >= 10
    # Every answer changed, and not all in the same way, which is the most a save
    # can have to write.
    payload = [
        {"question_id": q["id"], "status": "answered", "chosen_option": "d", "guessed": True}
        if q["number"] % 3
        else {"question_id": q["id"], "status": "skipped", "chosen_option": None, "guessed": False}
        for q in questions
    ]

    queries = []
    engine = db.get_engine()
    listener = lambda *args: queries.append(args[2])  # noqa: E731
    event.listen(engine, "before_cursor_execute", listener)
    try:
        saved = client.put(f"/v1/mocks/{mock_id}/responses", json={"responses": payload})
        save_queries = len(queries)
        updates = [q for q in queries if q.startswith("UPDATE responses")]
        queries.clear()
        confirmed = client.post(
            f"/v1/mocks/{mock_id}/responses/confirm", json={"skip_undetected": True}
        )
        confirm_queries = len(queries)
    finally:
        event.remove(engine, "before_cursor_execute", listener)

    assert saved.status_code == 200, saved.text
    assert confirmed.status_code == 200, confirmed.text
    assert len(updates) == 1, "every changed answer goes to the database together"
    assert save_queries <= 12, save_queries
    assert confirm_queries <= 14, confirm_queries


def test_a_website_on_another_address_signs_in_with_a_token(harness):
    """The hosted website is plain files on one address and the API is on another.
    A cookie between the two is a third-party cookie, which browsers block."""
    from fastapi.testclient import TestClient

    visitor = TestClient(harness.app)
    signed_in = visitor.post("/v1/auth/dev", json={"email": "token@example.com", "name": "T"})
    assert signed_in.status_code == 200, signed_in.text
    token = signed_in.json()["token"]
    assert signed_in.json()["email"] == "token@example.com"

    # A browser there sends no cookie, only the token.
    bare = TestClient(harness.app)
    assert bare.get("/v1/me").status_code == 401
    me = bare.get("/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == "token@example.com"
    assert "token" not in me.json(), "the token is given once, at sign-in"
    assert bare.get("/v1/mocks", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    forged = bare.get("/v1/me", headers={"Authorization": "Bearer not-a-token"})
    assert forged.status_code == 401

    # The browser first asks whether that address may send the token at all.
    origin = harness.settings.web_origin.split(",")[0]
    asked = bare.options(
        "/v1/mocks",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert asked.status_code == 200
    assert asked.headers["access-control-allow-origin"] == origin
    assert "authorization" in asked.headers["access-control-allow-headers"].lower()
    stranger = bare.options(
        "/v1/mocks",
        headers={"Origin": "https://elsewhere.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in stranger.headers
