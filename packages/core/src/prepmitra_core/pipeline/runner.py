"""Run queued jobs. Used by the worker process and by tests."""

from __future__ import annotations

import logging

from prepmitra_ai import AIProvider
from sqlalchemy.orm import Session

from .. import jobs
from ..db import new_session
from ..models import Job, Mock
from ..settings import Settings
from ..storage import Storage
from . import stages
from .context import PipelineContext, StageFailure

log = logging.getLogger("prepmitra.pipeline")

# How long finalize waits before checking again that the key and tags are ready.
FINALIZE_WAIT_SECONDS = 2

# Failing one of these stops the mock. The others fail quietly with a note.
BLOCKING = {jobs.EXTRACT, jobs.CAPTURE_ANSWERS, jobs.FINALIZE}


def run_job(
    session: Session, job: Job, storage: Storage, ai: AIProvider | None, settings: Settings
) -> None:
    """Run one claimed job and record how it ended."""
    mock = session.get(Mock, job.mock_id)
    if mock is None:
        jobs.mark_done(session, job)
        return
    ctx = PipelineContext(session=session, storage=storage, ai=ai, settings=settings)
    try:
        if job.kind == jobs.EXTRACT:
            stages.run_extract(ctx, mock)
        elif job.kind == jobs.CAPTURE_ANSWERS:
            stages.run_capture_answers(ctx, mock)
        elif job.kind == jobs.PREPARE_KEY:
            stages.run_prepare_key(ctx, mock)
        elif job.kind == jobs.TAG:
            stages.run_tag(ctx, mock)
        elif job.kind == jobs.FINALIZE:
            if not stages.run_finalize(ctx, mock):
                session.commit()
                jobs.defer(session, job, FINALIZE_WAIT_SECONDS)
                return
        elif job.kind == jobs.EXPLAIN:
            stages.run_explain(ctx, mock)
        else:
            raise StageFailure(f"Unknown job kind: {job.kind}")
        session.commit()
        jobs.mark_done(session, job)
    except StageFailure as exc:
        session.rollback()
        _fail(session, job, str(exc), retry=False)
    except Exception as exc:  # unexpected: retry, then give up
        log.exception("Job %s (%s) failed", job.id, job.kind)
        session.rollback()
        _fail(session, job, f"{type(exc).__name__}: {exc}", retry=True)


def _fail(session: Session, job: Job, error: str, retry: bool) -> None:
    job = session.get(Job, job.id)  # reload after the rollback
    if job is None:
        return
    if not retry:
        job.attempts = job.max_attempts
    will_retry = jobs.mark_failed(session, job, error)
    if will_retry or job.kind not in BLOCKING:
        return
    mock = session.get(Mock, job.mock_id)
    if mock is not None:
        mock.status = "failed"
        mock.failure_reason = (
            error if not retry else "Something went wrong while processing this mock. Try again."
        )
        session.commit()


def run_pending(
    storage: Storage, ai: AIProvider | None, settings: Settings, limit: int = 100
) -> int:
    """Run jobs that are due until none remain. Returns how many were run."""
    count = 0
    while count < limit:
        session = new_session()
        try:
            job = jobs.claim_next(session)
            if job is None:
                return count
            run_job(session, job, storage, ai, settings)
            count += 1
        finally:
            session.close()
    return count
