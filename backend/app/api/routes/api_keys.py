"""Live Website Widget API Keys CRUD (`GET / POST / DELETE /api-keys`).

Generates high-entropy `nx_live_*` API keys, returns the raw secret ONCE on
creation, stores only its SHA-256 hash in `app_meta.api_keys`, and records
every mint/revoke action in the immutable `audit_logs` ledger.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import require_manage_api_keys
from app.db.session import get_db
from app.db.tables import ApiKey, User
from app.services.audit import extract_client_ip, record_audit_event

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class ApiKeyCreateRequest(BaseModel):
    label: str = Field(min_length=2, max_length=120)
    rate_limit_per_minute: int = Field(default=60, ge=5, le=2000)


class ApiKeyPublic(BaseModel):
    id: int
    company_id: str
    label: str
    key_prefix: str
    key_hash: str
    rate_limit_per_minute: int
    is_active: bool
    status: str
    last_used_at: datetime | None = None
    created_at: datetime


class ApiKeyCreatedResponse(ApiKeyPublic):
    raw_key: str


def _serialize_key(row: ApiKey) -> ApiKeyPublic:
    return ApiKeyPublic(
        id=row.id,
        company_id=row.company_id,
        label=row.name,
        key_prefix=row.key_prefix,
        key_hash=f"sha256:{row.key_hash}",
        rate_limit_per_minute=row.rate_limit_per_minute,
        is_active=row.is_active,
        status="active" if row.is_active else "revoked",
        last_used_at=row.last_used_at,
        created_at=row.created_at,
    )


@router.get("", response_model=list[ApiKeyPublic])
def list_api_keys(
    actor: User = Depends(require_manage_api_keys),
    db: Session = Depends(get_db),
) -> list[ApiKeyPublic]:
    """List tenant-scoped widget API keys (SHA-256 hashes only, never raw secrets)."""
    rows = list(
        db.scalars(
            select(ApiKey)
            .where(ApiKey.company_id == actor.company_id)
            .order_by(ApiKey.created_at.desc(), ApiKey.id.desc())
        ).all()
    )
    return [_serialize_key(r) for r in rows]


@router.post("", response_model=ApiKeyCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: ApiKeyCreateRequest,
    request: Request,
    actor: User = Depends(require_manage_api_keys),
    db: Session = Depends(get_db),
) -> ApiKeyCreatedResponse:
    """Mint a new `X-API-Key`, persist only its SHA-256 digest, and return raw key once."""
    raw_secret = f"nx_live_{secrets.token_urlsafe(24)}"
    key_prefix = raw_secret[:14]
    key_hash = hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()

    row = ApiKey(
        company_id=actor.company_id,
        name=payload.label.strip(),
        key_prefix=key_prefix,
        key_hash=key_hash,
        rate_limit_per_minute=payload.rate_limit_per_minute,
        is_active=True,
    )
    db.add(row)
    db.flush()

    record_audit_event(
        db,
        company_id=actor.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="api_key.create",
        resource_type="api_key",
        resource_id=str(row.id),
        details={"label": row.name, "key_prefix": key_prefix, "rate_limit": row.rate_limit_per_minute},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(row)

    base = _serialize_key(row)
    return ApiKeyCreatedResponse(**base.model_dump(), raw_key=raw_secret)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    key_id: int,
    request: Request,
    actor: User = Depends(require_manage_api_keys),
    db: Session = Depends(get_db),
) -> None:
    """Revoke (deactivate) a tenant-scoped API key and log to immutable audit trail."""
    row = db.scalar(
        select(ApiKey).where(
            ApiKey.id == key_id,
            ApiKey.company_id == actor.company_id,
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found.")

    row.is_active = False
    record_audit_event(
        db,
        company_id=actor.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="api_key.revoke",
        resource_type="api_key",
        resource_id=str(row.id),
        details={"label": row.name, "key_prefix": row.key_prefix},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
