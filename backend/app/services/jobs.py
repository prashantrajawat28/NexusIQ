"""Postgres-backed async job queue (`SELECT ... FOR UPDATE SKIP LOCKED` + heartbeat)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.db.tables import IngestionJob


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def enqueue_ingestion_job(
    db: Session,
    *,
    company_id: str,
    doc_id: str,
    note: str = "Queued for ingestion",
    commit: bool = True,
) -> IngestionJob:
    """Create a new queued ingestion job row."""
    job = IngestionJob(
        company_id=company_id,
        job_id=f"job_{uuid.uuid4().hex[:16]}",
        doc_id=doc_id,
        status="queued",
        progress_pct=0,
        progress_note=note,
        attempts=0,
    )
    db.add(job)
    if commit:
        db.commit()
        db.refresh(job)
    else:
        db.flush()
    return job


def requeue_stale_jobs(db: Session, *, stale_after_seconds: int = 120) -> int:
    """Re-queue running jobs whose worker crashed and stopped updating `heartbeat_at`."""
    cutoff = utc_now() - timedelta(seconds=stale_after_seconds)
    running_jobs = list(
        db.scalars(select(IngestionJob).where(IngestionJob.status == "running")).all()
    )
    recovered = 0
    for job in running_jobs:
        hb = _as_utc(job.heartbeat_at) if job.heartbeat_at is not None else _as_utc(job.updated_at)
        if hb <= cutoff:
            job.status = "queued"
            job.locked_by = None
            job.heartbeat_at = None
            job.progress_note = "Recovered after stale worker heartbeat"
            recovered += 1
    if recovered:
        db.commit()
    return recovered


def claim_next_job(
    db: Session,
    *,
    worker_id: str,
    stale_after_seconds: int = 120,
) -> IngestionJob | None:
    """Atomically claim the oldest queued job using `FOR UPDATE SKIP LOCKED` on PostgreSQL."""
    requeue_stale_jobs(db, stale_after_seconds=stale_after_seconds)

    stmt = (
        select(IngestionJob)
        .where(IngestionJob.status == "queued")
        .order_by(IngestionJob.created_at.asc(), IngestionJob.id.asc())
        .limit(1)
    )
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    job = db.scalar(stmt)
    if job is None:
        return None

    now = utc_now()
    job.status = "running"
    job.locked_by = worker_id
    job.heartbeat_at = now
    job.attempts += 1
    job.progress_pct = 5
    job.progress_note = f"Claimed by {worker_id}"
    db.commit()
    db.refresh(job)
    return job


def update_job_progress(
    db: Session,
    job: IngestionJob,
    *,
    progress_pct: int,
    progress_note: str,
) -> None:
    """Persist live progress and refresh worker heartbeat."""
    job.progress_pct = max(0, min(100, progress_pct))
    job.progress_note = progress_note[:255]
    job.heartbeat_at = utc_now()
    db.commit()
