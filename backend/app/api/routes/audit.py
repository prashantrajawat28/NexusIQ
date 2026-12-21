"""Read-only inspection of append-only `app_meta.audit_logs` (`admin` & `super_admin`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import AuditLogPage, AuditLogPublic
from app.core.permissions import require_view_audit
from app.db.session import get_db
from app.db.tables import AuditLog, User

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=AuditLogPage)
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None),
    actor_email: str | None = Query(default=None),
    company_id: str | None = Query(default=None),
    actor: User = Depends(require_view_audit),
    db: Session = Depends(get_db),
) -> AuditLogPage:
    """Paginated read-only inspection of immutable security/operational audit logs."""
    scoped_company = company_id if (actor.role == "super_admin" and company_id) else actor.company_id

    filters = [AuditLog.company_id == scoped_company]
    if action:
        filters.append(AuditLog.action == action.strip())
    if actor_email:
        filters.append(AuditLog.actor_email == actor_email.strip().lower())

    total = int(db.scalar(select(func.count(AuditLog.id)).where(*filters)) or 0)
    rows = list(
        db.scalars(
            select(AuditLog)
            .where(*filters)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )

    return AuditLogPage(
        total=total,
        limit=limit,
        offset=offset,
        items=[AuditLogPublic.model_validate(row) for row in rows],
    )
