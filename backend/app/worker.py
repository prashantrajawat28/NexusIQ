"""Standalone background ingestion worker process (`python -m app.worker`).

Polls `app_meta.ingestion_jobs` using PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED`
so multiple worker replicas can run concurrently without double-processing files.
"""

from __future__ import annotations

import os
import socket
import time

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.services.ingestion_worker import process_ingestion_job
from app.services.jobs import claim_next_job


def run_worker_once(worker_id: str) -> bool:
    """Claim and process a single queued job. Returns True if work was processed."""
    settings = get_settings()
    session_factory = get_session_factory()
    with session_factory() as db:
        job = claim_next_job(
            db,
            worker_id=worker_id,
            stale_after_seconds=settings.worker_heartbeat_timeout_seconds,
        )
        if job is None:
            return False
        process_ingestion_job(db, job, settings=settings)
        return True


def main(poll_interval_seconds: float = 2.0) -> None:
    worker_id = f"{socket.gethostname()}-{os.getpid()}"
    print(f"[NexusIQ Worker] Started worker_id='{worker_id}' (poll={poll_interval_seconds}s)")
    try:
        while True:
            did_work = run_worker_once(worker_id)
            if not did_work:
                time.sleep(poll_interval_seconds)
    except KeyboardInterrupt:
        print(f"[NexusIQ Worker] Graceful shutdown for worker_id='{worker_id}'")


if __name__ == "__main__":
    main()
