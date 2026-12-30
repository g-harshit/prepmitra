"""A mock's life: create, upload, check questions, confirm answers, report."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from prepmitra_ai import AIProvider
from prepmitra_core import beliefs, jobs
from prepmitra_core.models import AnswerKeyEntry, ExamPaper, Mock, MockFile, Response, User
from prepmitra_core.reports import build_report, build_trends, score_mock
from prepmitra_core.services import delete_mock
from prepmitra_core.settings import Settings
from prepmitra_core.storage import Storage, file_key
from sqlalchemy import select
from sqlalchemy.orm import Session, object_session
from sqlalchemy.orm.attributes import flag_modified

from ..deps import (
    current_user,
    get_ai,
    get_session,
    get_settings,
    get_storage,
    owned_mock,
    owned_question,
)
from ..schemas import (
    ConfirmResponsesIn,
    KeyUpdate,
    MockCreate,
    MockCreated,
    MockOut,
    QuestionOut,
    QuestionUpdate,
    ResponsesIn,
    UploadTarget,
)
from ..serializers import mock_out, mocks_out, question_out

router = APIRouter(tags=["mocks"])

PDF = "application/pdf"
# While a mock is in one of these states the worker is busy with it.
PROCESSING = ("extracting", "capturing_answers", "analyzing")


def _require_status(mock: Mock, *allowed: str) -> None:
    if mock.status not in allowed:
        raise HTTPException(409, f"This step is not available while the mock is '{mock.status}'.")


def _rescore(mock: Mock) -> None:
    if mock.status == "report_ready":
        mock.score = score_mock(mock).score
        # An answer or the key changed after the report: what the answers show
        # about the user's beliefs may have changed with it.
        session = object_session(mock)
        if session is not None:
            beliefs.refresh_later(session, mock)


# ---------- create, start, list, delete ----------


@router.post("/mocks", response_model=MockCreated, status_code=201)
def create_mock(
    body: MockCreate,
    session: Session = Depends(get_session),
    storage: Storage = Depends(get_storage),
    user: User = Depends(current_user),
) -> MockCreated:
    paper = session.get(ExamPaper, body.exam_paper_id)
    if paper is None or not paper.active:
        raise HTTPException(404, "That exam paper is not supported.")
    busy = session.scalar(
        select(Mock.id).where(Mock.user_id == user.id, Mock.status.in_(PROCESSING)).limit(1)
    )
    if busy is not None:
        # Protection against abuse, not a product limit: one mock at a time per user.
        raise HTTPException(
            409, "Another mock is still being processed. Try again when it is done."
        )
    kinds = list(dict.fromkeys(body.files))
    if "paper" not in kinds:
        raise HTTPException(422, "The mock paper is required.")

    mock = Mock(
        user_id=user.id,
        exam_paper_id=paper.id,
        title=body.title.strip(),
        provider_name=body.provider_name.strip(),
        notes=[],
    )
    session.add(mock)
    session.flush()
    uploads = {}
    for kind in kinds:
        key = file_key(user.id, mock.id, kind)
        session.add(MockFile(mock_id=mock.id, kind=kind, storage_key=key))
        uploads[kind] = UploadTarget(
            url=storage.upload_url(key, PDF), headers={"Content-Type": PDF}
        )
    session.flush()
    session.refresh(mock)
    return MockCreated(mock=mock_out(mock), uploads=uploads)


@router.post("/mocks/{mock_id}/start", response_model=MockOut)
def start_mock(
    mock_id: uuid.UUID,
    session: Session = Depends(get_session),
    storage: Storage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    user: User = Depends(current_user),
) -> MockOut:
    """Confirm the uploads arrived and start the pipeline.

    Also used to read the paper again, before the questions are confirmed.
    """
    mock = owned_mock(session, user, mock_id)
    _require_status(mock, "created", "failed", "questions_ready")
    limit = settings.max_file_mb * 1024 * 1024
    for file in list(mock.files):
        if not storage.exists(file.storage_key):
            if file.kind == "paper":
                raise HTTPException(422, "The mock paper has not finished uploading.")
            session.delete(file)  # an optional file that was never uploaded
            continue
        file.size_bytes = storage.size(file.storage_key)
        if file.size_bytes > limit:
            raise HTTPException(
                413, f"The {file.kind.replace('_', ' ')} is larger than {settings.max_file_mb} MB."
            )
    mock.status = "extracting"
    mock.failure_reason = None
    mock.notes = []
    jobs.enqueue(session, mock.id, jobs.EXTRACT)
    session.flush()
    session.refresh(mock)
    return mock_out(mock)


@router.get("/mocks", response_model=list[MockOut])
def list_mocks(
    session: Session = Depends(get_session), user: User = Depends(current_user)
) -> list[MockOut]:
    mocks = session.scalars(
        select(Mock).where(Mock.user_id == user.id).order_by(Mock.created_at.desc())
    )
    return mocks_out(session, list(mocks))


@router.get("/mocks/{mock_id}", response_model=MockOut)
def read_mock(
    mock_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> MockOut:
    return mock_out(owned_mock(session, user, mock_id))


@router.delete("/mocks/{mock_id}", status_code=204)
def remove_mock(
    mock_id: uuid.UUID,
    session: Session = Depends(get_session),
    storage: Storage = Depends(get_storage),
    user: User = Depends(current_user),
) -> None:
    """Delete the mock, its uploaded files and all its results."""
    delete_mock(session, storage, owned_mock(session, user, mock_id))


# ---------- question check ----------


@router.get("/mocks/{mock_id}/questions", response_model=list[QuestionOut])
def list_questions(
    mock_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> list[QuestionOut]:
    mock = owned_mock(session, user, mock_id)
    ready = mock.status == "report_ready"
    return [question_out(q, ready, user.explanation_language) for q in mock.questions]


@router.patch("/mocks/{mock_id}/questions/{question_id}", response_model=QuestionOut)
def update_question(
    mock_id: uuid.UUID,
    question_id: uuid.UUID,
    body: QuestionUpdate,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> QuestionOut:
    """Correct a question's text or options, or exclude it from the analysis."""
    mock, question = owned_question(session, user, question_id)
    if mock.id != mock_id:
        raise HTTPException(404, "Question not found.")
    changes = body.model_dump(exclude_unset=True)
    if changes.keys() - {"excluded"}:
        # Wording can change only before the analysis starts.
        _require_status(mock, "questions_ready")
    else:
        _require_status(mock, "questions_ready", "answers_ready", "report_ready")
    if "text_en" in changes:
        question.text_en = (body.text_en or "").strip() or None
    if "text_hi" in changes:
        question.text_hi = (body.text_hi or "").strip() or None
    if body.options is not None:
        question.options = {
            key: {lang: text.strip() for lang, text in versions.items() if text.strip()}
            for key, versions in body.options.items()
        }
    if changes.keys() - {"excluded"}:
        question.confidence = 1.0
        question.source = "user"
    if body.excluded is not None:
        question.excluded = body.excluded
    session.flush()
    _rescore(mock)
    return question_out(question, mock.status == "report_ready", user.explanation_language)


@router.post("/mocks/{mock_id}/questions/confirm", response_model=MockOut)
def confirm_questions(
    mock_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> MockOut:
    """Finish the question check. Answer capture, the key and tagging start together."""
    mock = owned_mock(session, user, mock_id)
    _require_status(mock, "questions_ready")
    if not any(not q.excluded for q in mock.questions):
        raise HTTPException(422, "Every question is excluded, so there is nothing to analyze.")
    mock.status = "capturing_answers"
    jobs.enqueue(session, mock.id, jobs.CAPTURE_ANSWERS)
    jobs.enqueue(session, mock.id, jobs.PREPARE_KEY)
    jobs.enqueue(session, mock.id, jobs.TAG)
    return mock_out(mock)


# ---------- answer grid ----------

SAVED_ANSWER_COLUMNS = ("status", "chosen_option", "guessed", "capture_source", "confidence")


@router.put("/mocks/{mock_id}/responses", response_model=MockOut)
def save_responses(
    mock_id: uuid.UUID,
    body: ResponsesIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> MockOut:
    """Save the answer grid. Works before confirmation and after the report is ready."""
    mock = owned_mock(session, user, mock_id)
    _require_status(mock, "answers_ready", "report_ready")
    questions = {q.id: q for q in mock.questions}
    for item in body.responses:
        question = questions.get(item.question_id)
        if question is None:
            raise HTTPException(404, "A question in this request does not belong to the mock.")
        if item.status == "answered" and item.chosen_option is None:
            raise HTTPException(422, f"Question {question.number} is answered but has no option.")
        if mock.status == "report_ready" and item.status == "not_detected":
            raise HTTPException(422, "After the report, an answer must be an option or skipped.")
        chosen = item.chosen_option if item.status == "answered" else None
        guessed = item.guessed and item.status == "answered"
        response = question.response
        if response is not None and (response.status, response.chosen_option, response.guessed) == (
            item.status,
            chosen,
            guessed,
        ):
            continue  # nothing to write for this question
        is_new = response is None
        response = response or Response(question_id=question.id)
        if (response.status, response.chosen_option) != (item.status, chosen):
            response.capture_source = "manual"
            response.confidence = 1.0
        response.status = item.status
        response.chosen_option = chosen
        response.guessed = guessed
        if is_new:
            question.response = response
        else:
            # Write the same columns for every changed answer. Rows that change
            # different columns are sent as separate statements, each a round trip
            # to the database: twelve changed answers took six statements.
            for column in SAVED_ANSWER_COLUMNS:
                flag_modified(response, column)
    session.flush()
    _rescore(mock)
    return mock_out(mock)


@router.post("/mocks/{mock_id}/responses/reread", response_model=MockOut)
def reread_responses(
    mock_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> MockOut:
    """Look for the user's answers in the files again. Replaces what is on the answer sheet."""
    mock = owned_mock(session, user, mock_id)
    _require_status(mock, "answers_ready")
    mock.status = "capturing_answers"
    jobs.enqueue(session, mock.id, jobs.CAPTURE_ANSWERS)
    return mock_out(mock)


@router.post("/mocks/{mock_id}/responses/confirm", response_model=MockOut)
def confirm_responses(
    mock_id: uuid.UUID,
    body: ConfirmResponsesIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> MockOut:
    """Finish answer confirmation and start the analysis."""
    mock = owned_mock(session, user, mock_id)
    _require_status(mock, "answers_ready")
    undetected = [
        q
        for q in mock.questions
        if not q.excluded and (q.response is None or q.response.status == "not_detected")
    ]
    if undetected and not body.skip_undetected:
        raise HTTPException(
            422,
            f"{len(undetected)} questions have no answer yet. "
            "Set each one to an option or to skipped.",
        )
    for question in undetected:
        response = question.response or Response(question_id=question.id)
        response.status = "skipped"
        response.chosen_option = None
        response.capture_source = "manual"
        question.response = response
    mock.status = "analyzing"
    jobs.enqueue(session, mock.id, jobs.FINALIZE)
    return mock_out(mock)


# ---------- answer key ----------


@router.patch("/mocks/{mock_id}/key/{question_id}", response_model=QuestionOut)
def override_key(
    mock_id: uuid.UUID,
    question_id: uuid.UUID,
    body: KeyUpdate,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> QuestionOut:
    """Set the correct option for one question. The change is recorded as the user's."""
    mock, question = owned_question(session, user, question_id)
    if mock.id != mock_id:
        raise HTTPException(404, "Question not found.")
    _require_status(mock, "report_ready")
    entry = question.key_entry or AnswerKeyEntry(question_id=question.id, source="user")
    entry.correct_option = body.correct_option
    entry.user_override = True
    entry.confidence = 1.0
    question.key_entry = entry
    if mock.key_source == "ai":
        mock.key_source = "ai_edited"
    elif mock.key_source == "none":
        mock.key_source = "manual"
    session.flush()
    _rescore(mock)
    return question_out(question, True, user.explanation_language)


# ---------- report ----------


@router.post("/mocks/{mock_id}/analysis/run", response_model=MockOut)
def run_analysis(
    mock_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
    ai: AIProvider | None = Depends(get_ai),
) -> MockOut:
    """Sort the questions that have no topic yet, then rebuild the report.

    For a mock that was scored while AI was off, or where tagging failed. The
    paper, the answers and the key are kept as they are.
    """
    mock = owned_mock(session, user, mock_id)
    _require_status(mock, "report_ready")
    if ai is None:
        raise HTTPException(409, "AI is switched off, so the topic analysis cannot run.")
    mock.status = "analyzing"
    jobs.enqueue(session, mock.id, jobs.TAG)
    jobs.enqueue(session, mock.id, jobs.FINALIZE)
    return mock_out(mock)


@router.get("/mocks/{mock_id}/report")
def read_report(
    mock_id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict[str, Any]:
    mock = owned_mock(session, user, mock_id)
    _require_status(mock, "report_ready")
    return build_report(mock)


@router.get("/trends")
def read_trends(
    session: Session = Depends(get_session), user: User = Depends(current_user)
) -> dict[str, Any]:
    return build_trends(session, user.id)
