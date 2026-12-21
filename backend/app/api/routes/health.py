"""Liveness and readiness probe (`GET /health`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.schemas import HealthResponse
from app.core.config import get_settings
from app.db.session import check_db_connection, get_db

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health_check(response: Response, db: Session = Depends(get_db)) -> HealthResponse:
    """Verify PostgreSQL connectivity and report active non-secret runtime profile."""
    settings = get_settings()
    try:
        db_ok = check_db_connection(db)
    except (SQLAlchemyError, OSError):
        db_ok = False

    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(
            status="degraded",
            database="unreachable",
            runtime=settings.public_runtime_summary(),
        )

    return HealthResponse(
        status="ok",
        database="ok",
        runtime=settings.public_runtime_summary(),
    )
