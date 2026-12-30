"""The job queue: a table in the database, claimed with row locks.

PostgreSQL's ``FOR UPDATE SKIP LOCKED`` lets several workers claim different
jobs safely. On SQLite the lock clause is ignored, so run a single worker.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Job, utcnow

EXTRACT = "extract"
CAPTURE_ANSWERS = "capture_answers"
PREPARE_KEY = "prepare_key"
TAG = "tag"
FINALIZE = "finalize"
EXPLAIN = "explain"
BELIEFS = "beliefs"

QUEUED, RUNNING, DONE, FAILED = "queued", "running", "done", "failed"
RETRY_DELAY_SECONDS = 5


def enqueue(session: Session, mock_id: uuid.UUID, kind: str, delay_seconds: float = 0) -> Job:
    """Queue a job, unless the same job is already waiting or running for this mock."""
    existing = session.scalar(
        select(Job).where(
            Job.mock_id == mock_id, Job.kind == kind, Job.status.in_([QUEUED, RUNNING])
        )
    )
    if existing is not None:
        return existing
    job = Job(mock_id=mock_id, kind=kind, run_after=utcnow() + timedelta(seconds=delay_seconds))
    session.add(job)
    session.flush()
    return job


def claim_next(session: Session) -> Job | None:
    """Take the oldest job that is due, mark it running and commit."""
    job = session.scalar(
        select(Job)
        .where(Job.status == QUEUED, Job.run_after <= utcnow())
        .order_by(Job.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        session.rollback()
        return None
    job.status = RUNNING
    job.attempts += 1
    session.commit()
    return job


def mark_done(session: Session, job: Job) -> None:
    job.status = DONE
    job.last_error = None
    session.commit()


def mark_failed(session: Session, job: Job, error: str) -> bool:
    """Record a failure. Returns True when the job will be retried."""
    job.last_error = error[:2000]
    retry = job.attempts < job.max_attempts
    if retry:
        job.status = QUEUED
        job.run_after = utcnow() + timedelta(seconds=RETRY_DELAY_SECONDS * job.attempts)
    else:
        job.status = FAILED
    session.commit()
    return retry


def defer(session: Session, job: Job, seconds: float) -> None:
    """Put a job back in the queue without counting this run as an attempt."""
    job.status = QUEUED
    job.attempts = max(job.attempts - 1, 0)
    job.run_after = utcnow() + timedelta(seconds=seconds)
    session.commit()


def has_unfinished(session: Session, mock_id: uuid.UUID, kinds: list[str]) -> bool:
    return (
        session.scalar(
            select(Job.id)
            .where(Job.mock_id == mock_id, Job.kind.in_(kinds), Job.status.in_([QUEUED, RUNNING]))
            .limit(1)
        )
        is not None
    )
