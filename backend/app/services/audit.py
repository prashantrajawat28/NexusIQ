"""Append-only security and operational audit logging service (`app_meta.audit_logs`).

By design this module exposes ONLY append operations — never UPDATE or DELETE —
so compliance trails remain tamper-evident.
"""

from __future__ import annotations

from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.db.tables import AuditLog


def extract_client_ip(request: Request | None) -> str | None:
    """Extract originating client IP (first X-Forwarded-For hop or socket host)."""
    if request is None:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first_ip = forwarded.split(",")[0].strip()
        if first_ip:
            return first_ip[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return None


def record_audit_event(
    db: Session,
    *,
    company_id: str,
    actor_email: str,
    action: str,
    resource_type: str = "",
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
    actor_user_id: int | None = None,
    ip_address: str | None = None,
    commit: bool = True,
) -> AuditLog:
    """Append an immutable audit log entry to `app_meta.audit_logs`."""
    entry = AuditLog(
        company_id=company_id,
        actor_user_id=actor_user_id,
        actor_email=actor_email,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
        ip_address=ip_address,
        created_at=utc_now(),
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    else:
        db.flush()
    return entry
