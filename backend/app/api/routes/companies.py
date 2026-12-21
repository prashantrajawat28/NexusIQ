"""Multi-tenant company onboarding & management (`super_admin` only)."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import (
    ApiKeyCreatedResponse,
    ApiKeyCreateRequest,
    ApiKeyPublic,
    CompanyCreateRequest,
    CompanyPublic,
    CompanyUpdateRequest,
)
from app.core.permissions import require_manage_api_keys, require_manage_companies
from app.core.security import hash_token
from app.db.session import get_db
from app.db.tables import ApiKey, Company, User
from app.services.audit import extract_client_ip, record_audit_event

router = APIRouter(prefix="/companies", tags=["companies"])


@router.get("", response_model=list[CompanyPublic])
def list_companies(
    actor: User = Depends(require_manage_companies),
    db: Session = Depends(get_db),
) -> list[Company]:
    """List all tenant companies across the platform (`super_admin` only)."""
    _ = actor
    stmt = select(Company).order_by(Company.created_at.desc(), Company.id.desc())
    return list(db.scalars(stmt).all())


@router.post("", response_model=CompanyPublic, status_code=status.HTTP_201_CREATED)
def create_company(
    payload: CompanyCreateRequest,
    request: Request,
    actor: User = Depends(require_manage_companies),
    db: Session = Depends(get_db),
) -> Company:
    """Onboard a new tenant company (`super_admin` only)."""
    existing = db.scalar(select(Company).where(Company.company_id == payload.company_id))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Company '{payload.company_id}' already exists.",
        )

    company = Company(
        company_id=payload.company_id,
        name=payload.name.strip(),
        status="active",
        config=payload.config,
    )
    db.add(company)
    db.flush()

    record_audit_event(
        db,
        company_id=company.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="company.create",
        resource_type="company",
        resource_id=company.company_id,
        details={"name": company.name},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(company)
    return company


@router.get("/{company_id}", response_model=CompanyPublic)
def get_company(
    company_id: str,
    actor: User = Depends(require_manage_companies),
    db: Session = Depends(get_db),
) -> Company:
    """Inspect a single tenant company (`super_admin` only)."""
    _ = actor
    company = db.scalar(select(Company).where(Company.company_id == company_id))
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    return company


@router.patch("/{company_id}", response_model=CompanyPublic)
def update_company(
    company_id: str,
    payload: CompanyUpdateRequest,
    request: Request,
    actor: User = Depends(require_manage_companies),
    db: Session = Depends(get_db),
) -> Company:
    """Update a tenant's display name, status, or config JSON (`super_admin` only)."""
    company = db.scalar(select(Company).where(Company.company_id == company_id))
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")

    if payload.status == "suspended" and company.company_id == actor.company_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot suspend your own active tenant company.",
        )

    changes: dict[str, object] = {}
    if payload.name is not None:
        company.name = payload.name.strip()
        changes["name"] = company.name
    if payload.status is not None:
        changes["status"] = {"from": company.status, "to": payload.status}
        company.status = payload.status
    if payload.config is not None:
        company.config = payload.config
        changes["config_updated"] = True

    record_audit_event(
        db,
        company_id=company.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="company.update",
        resource_type="company",
        resource_id=company.company_id,
        details=changes,
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(company)
    return company


# ---------------------------------------------------------------------------
# Tenant External Widget API Keys (`admin` for own company / `super_admin`)
# ---------------------------------------------------------------------------


def _ensure_api_key_tenant_access(actor: User, company_id: str) -> None:
    if actor.role != "super_admin" and actor.company_id != company_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only manage API keys for your own company.",
        )


@router.get("/{company_id}/api-keys", response_model=list[ApiKeyPublic])
def list_company_api_keys(
    company_id: str,
    actor: User = Depends(require_manage_api_keys),
    db: Session = Depends(get_db),
) -> list[ApiKey]:
    """List external widget API keys for a tenant (hashed secrets are never returned)."""
    _ensure_api_key_tenant_access(actor, company_id)
    stmt = (
        select(ApiKey)
        .where(ApiKey.company_id == company_id)
        .order_by(ApiKey.created_at.desc(), ApiKey.id.desc())
    )
    return list(db.scalars(stmt).all())


@router.post(
    "/{company_id}/api-keys",
    response_model=ApiKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_company_api_key(
    company_id: str,
    payload: ApiKeyCreateRequest,
    request: Request,
    actor: User = Depends(require_manage_api_keys),
    db: Session = Depends(get_db),
) -> ApiKeyCreatedResponse:
    """Mint a new SHA-256 hashed external widget API key (plaintext returned once)."""
    _ensure_api_key_tenant_access(actor, company_id)
    company = db.scalar(select(Company).where(Company.company_id == company_id))
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")

    raw_secret = f"nxq_live_{secrets.token_urlsafe(24)}"
    key_prefix = raw_secret[:16]
    row = ApiKey(
        company_id=company_id,
        name=payload.name.strip(),
        key_prefix=key_prefix,
        key_hash=hash_token(raw_secret),
        rate_limit_per_minute=payload.rate_limit_per_minute,
        is_active=True,
    )
    db.add(row)
    db.flush()

    record_audit_event(
        db,
        company_id=company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="api_key.create",
        resource_type="api_key",
        resource_id=str(row.id),
        details={"name": row.name, "key_prefix": key_prefix},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(row)

    base = ApiKeyPublic.model_validate(row)
    return ApiKeyCreatedResponse(**base.model_dump(), api_key=raw_secret)


@router.delete("/{company_id}/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_company_api_key(
    company_id: str,
    key_id: int,
    request: Request,
    actor: User = Depends(require_manage_api_keys),
    db: Session = Depends(get_db),
) -> None:
    """Revoke and delete an external widget API key for a tenant."""
    _ensure_api_key_tenant_access(actor, company_id)
    row = db.scalar(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.company_id == company_id)
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found.")

    key_name = row.name
    db.delete(row)
    record_audit_event(
        db,
        company_id=company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="api_key.delete",
        resource_type="api_key",
        resource_id=str(key_id),
        details={"name": key_name},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
