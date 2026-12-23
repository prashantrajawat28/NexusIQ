"""Tenant-scoped user lifecycle management (`admin` & `super_admin`).

Enforces four critical security invariants:
  1. Multi-Tenant Isolation: `admin` actors can ONLY view/create/modify users
     in their own `company_id`; cross-tenant IDs return 404 to prevent probing.
  2. Privilege Ceiling: `admin` actors cannot create, promote to, or alter
     `super_admin` accounts.
  3. Self-Deactivation Guard: No admin may deactivate their own account.
  4. Last Active Admin Guard: No tenant can be left with zero active admins.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import UserCreateRequest, UserPublic, UserUpdateRequest
from app.core.permissions import require_manage_users
from app.core.security import hash_password, revoke_all_user_tokens
from app.db.session import get_db
from app.db.tables import Company, User
from app.services.audit import extract_client_ip, record_audit_event

router = APIRouter(prefix="/users", tags=["users"])

_ADMIN_ROLES = ("admin", "super_admin")


def _active_admin_count(db: Session, company_id: str) -> int:
    count = db.scalar(
        select(func.count(User.id)).where(
            User.company_id == company_id,
            User.role.in_(_ADMIN_ROLES),
            User.is_active.is_(True),
        )
    )
    return int(count or 0)


def _get_scoped_target(db: Session, actor: User, user_id: int) -> User:
    stmt = select(User).where(User.id == user_id)
    if actor.role != "super_admin":
        stmt = stmt.where(User.company_id == actor.company_id)
    target = db.scalar(stmt)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return target


@router.get("", response_model=list[UserPublic])
def list_users(
    company_id: str | None = Query(default=None),
    actor: User = Depends(require_manage_users),
    db: Session = Depends(get_db),
) -> list[User]:
    """List users scoped strictly to actor's company (or filtered company for super_admin)."""
    target_company = company_id if (actor.role == "super_admin" and company_id) else actor.company_id
    stmt = (
        select(User)
        .where(User.company_id == target_company)
        .order_by(User.created_at.desc(), User.id.desc())
    )
    return list(db.scalars(stmt).all())


@router.post("", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    request: Request,
    actor: User = Depends(require_manage_users),
    db: Session = Depends(get_db),
) -> User:
    """Create a tenant-scoped user with Argon2id password hashing."""
    if actor.role != "super_admin":
        if payload.company_id is not None and payload.company_id != actor.company_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admins can only create users inside their own company.",
            )
        if payload.role == "super_admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only a super_admin can create another super_admin.",
            )
        target_company_id = actor.company_id
    else:
        target_company_id = payload.company_id or actor.company_id

    company = db.scalar(select(Company).where(Company.company_id == target_company_id))
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Company '{target_company_id}' does not exist.",
        )

    normalized_email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered.",
        )

    new_user = User(
        company_id=target_company_id,
        email=normalized_email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        must_change_password=True,
        role=payload.role,
        is_active=True,
    )
    db.add(new_user)
    db.flush()

    record_audit_event(
        db,
        company_id=target_company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="user.create",
        resource_type="user",
        resource_id=str(new_user.id),
        details={"email": new_user.email, "role": new_user.role},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(new_user)
    return new_user


@router.patch("/{user_id}", response_model=UserPublic)
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    request: Request,
    actor: User = Depends(require_manage_users),
    db: Session = Depends(get_db),
) -> User:
    """Update a user's name, role, or active status with admin lockout guards."""
    target = _get_scoped_target(db, actor, user_id)

    if actor.role != "super_admin" and (
        target.role == "super_admin" or payload.role == "super_admin"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a super_admin can assign or modify super_admin accounts.",
        )

    if payload.is_active is False and target.id == actor.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate yourself.",
        )

    was_active_admin = target.is_active and target.role in _ADMIN_ROLES
    next_role = payload.role if payload.role is not None else target.role
    next_active = payload.is_active if payload.is_active is not None else target.is_active
    will_be_active_admin = next_active and next_role in _ADMIN_ROLES

    if (
        was_active_admin
        and not will_be_active_admin
        and _active_admin_count(db, target.company_id) <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove or demote the last active admin.",
        )

    changes: dict[str, object] = {}
    if payload.full_name is not None:
        target.full_name = payload.full_name.strip()
        changes["full_name"] = target.full_name
    if payload.role is not None and payload.role != target.role:
        changes["role"] = {"from": target.role, "to": payload.role}
        target.role = payload.role
    if payload.is_active is not None and payload.is_active != target.is_active:
        changes["is_active"] = {"from": target.is_active, "to": payload.is_active}
        target.is_active = payload.is_active
        if not payload.is_active:
            revoke_all_user_tokens(db, user_id=target.id)

    record_audit_event(
        db,
        company_id=target.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="user.update",
        resource_type="user",
        resource_id=str(target.id),
        details=changes,
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(target)
    return target


@router.delete("/{user_id}", response_model=UserPublic)
def deactivate_user(
    user_id: int,
    request: Request,
    actor: User = Depends(require_manage_users),
    db: Session = Depends(get_db),
) -> User:
    """Soft-deactivate a user and revoke all their refresh sessions."""
    target = _get_scoped_target(db, actor, user_id)

    if actor.role != "super_admin" and target.role == "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a super_admin can deactivate a super_admin account.",
        )

    if target.id == actor.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate yourself.",
        )

    if (
        target.is_active
        and target.role in _ADMIN_ROLES
        and _active_admin_count(db, target.company_id) <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove or demote the last active admin.",
        )

    target.is_active = False
    revoked_count = revoke_all_user_tokens(db, user_id=target.id)

    record_audit_event(
        db,
        company_id=target.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="user.deactivate",
        resource_type="user",
        resource_id=str(target.id),
        details={"email": target.email, "revoked_sessions": revoked_count},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(target)
    return target
