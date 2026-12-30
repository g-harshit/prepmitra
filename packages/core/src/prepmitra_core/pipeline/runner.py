"""Run queued jobs. Used by the worker process and by tests."""

from __future__ import annotations

import logging
import time

from prepmitra_ai import AIProvider
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import jobs, practice
from ..db import new_session
from ..models import Job, Mock, PracticeSet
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
        elif job.kind == jobs.BELIEFS:
            stages.run_beliefs(ctx, mock)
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


def run_practice_set(
    session: Session,
    practice_set: PracticeSet,
    storage: Storage,
    ai: AIProvider | None,
    settings: Settings,
) -> None:
    """Prepare one claimed practice test. A failure puts it back to be tried again,
    up to the limit that ``claim_preparing`` keeps."""
    set_id = practice_set.id
    started = time.monotonic()
    ctx = PipelineContext(session=session, storage=storage, ai=ai, settings=settings)
    try:
        practice.prepare_set(ctx, practice_set)
        session.commit()
    except Exception:
        log.exception("Preparing practice test %s failed", set_id)
        session.rollback()
        again = session.get(PracticeSet, set_id)
        if again is not None:
            again.status = practice.PREPARING
            session.commit()
        return
    log.info(
        "Practice test %s ended as %s with %d questions after %.1f s.",
        set_id,
        practice_set.status,
        len(practice_set.items),
        time.monotonic() - started,
    )


INTERRUPTED = "The server stopped while it was working on this mock, more than once. Try again."


def recover_interrupted() -> int:
    """Deal with jobs that a worker left marked as running when it died.

    Called once when a worker starts. With a single worker, any job still marked
    running at that moment belongs to a process that no longer exists, and without
    this its mock would wait for ever. The job goes back in the queue, unless it
    has already used its attempts: a job that keeps taking the server down with
    it is stopped, and its mock is marked failed so the user can see it.
    """
    session = new_session()
    try:
        orphans = session.scalars(select(Job).where(Job.status == jobs.RUNNING)).all()
        for job in orphans:
            if job.attempts < job.max_attempts:
                job.status = jobs.QUEUED
                job.run_after = jobs.utcnow()
                log.warning("Job %s (%s) was interrupted; queued again.", job.id, job.kind)
                continue
            job.status = jobs.FAILED
            job.last_error = INTERRUPTED
            log.error(
                "Job %s (%s) was interrupted %d times; giving up.", job.id, job.kind, job.attempts
            )
            mock = session.get(Mock, job.mock_id)
            if mock is not None and job.kind in BLOCKING:
                mock.status = "failed"
                mock.failure_reason = INTERRUPTED
        waiting_again = practice.requeue_interrupted(session)
        session.commit()
        return len(orphans) + waiting_again
    finally:
        session.close()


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
                # Mocks first. A practice test waits for the worker only when the
                # question bank is short of questions for it.
                practice_set = practice.claim_preparing(session)
                if practice_set is None:
                    return count
                run_practice_set(session, practice_set, storage, ai, settings)
                count += 1
                continue
            started = time.monotonic()
            log.info(
                "Job %s for mock %s started (attempt %d).", job.kind, job.mock_id, job.attempts
            )
            run_job(session, job, storage, ai, settings)
            log.info(
                "Job %s for mock %s ended as %s after %.1f s.",
                job.kind,
                job.mock_id,
                job.status,
                time.monotonic() - started,
            )
            count += 1
        finally:
            session.close()
    return count
