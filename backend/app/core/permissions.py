"""Code-enforced 4-role multi-tenant RBAC dependencies for FastAPI routes.

Role capabilities are defined in application code (not mutable DB tables) to
prevent database-level privilege escalation and keep OpenAPI security specs
explicit. Aligned with PRD_NEXTGEN_CHATBOT.md v2.1.0 §6.1 (FR-6.1).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import company_id_var
from app.core.security import TokenError, decode_access_token
from app.db.session import get_db
from app.db.tables import Company, User

Role = Literal["viewer", "member", "admin", "super_admin"]
VALID_ROLES: frozenset[str] = frozenset({"viewer", "member", "admin", "super_admin"})

_VIEWER_PERMISSIONS: frozenset[str] = frozenset({"chat"})
_MEMBER_PERMISSIONS: frozenset[str] = _VIEWER_PERMISSIONS | frozenset(
    {
        "view_documents",
        "manage_documents",
        "manage_sources",
    }
)
_ADMIN_PERMISSIONS: frozenset[str] = _MEMBER_PERMISSIONS | frozenset(
    {
        "manage_users",
        "view_audit",
        "manage_websites",
        "manage_api_keys",
    }
)
_SUPER_ADMIN_PERMISSIONS: frozenset[str] = _ADMIN_PERMISSIONS | frozenset(
    {
        "manage_companies",
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "viewer": _VIEWER_PERMISSIONS,
    "member": _MEMBER_PERMISSIONS,
    "admin": _ADMIN_PERMISSIONS,
    "super_admin": _SUPER_ADMIN_PERMISSIONS,
}

_bearer_scheme = HTTPBearer(auto_error=False)


def has_permission(role: str, permission: str) -> bool:
    """Return True if the given role grants the requested capability key."""
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def permissions_for_role(role: str) -> list[str]:
    """Return sorted permission keys granted to a role (useful for /auth/me UI gating)."""
    return sorted(ROLE_PERMISSIONS.get(role, frozenset()))


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate Bearer JWT and load the live active User & active Company.

    Loading the DB user guarantees immediate enforcement when an admin
    deactivates a user, demotes a role, or suspends a tenant company — rather
    than waiting until the access JWT expires.
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (TokenError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalid or expired.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is deactivated.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if payload.get("company_id") != user.company_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tenant scope mismatch.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    company = db.scalar(select(Company).where(Company.company_id == user.company_id))
    if company is None or company.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant company is suspended.",
        )

    company_id_var.set(user.company_id)
    return user


def require_permission(permission: str) -> Callable[..., User]:
    """FastAPI dependency factory enforcing a single RBAC permission key."""

    def _guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.must_change_password:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Password change required before accessing the workspace.",
            )
        if not has_permission(current_user.role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Your role ({current_user.role}) does not have the "
                    f"'{permission}' permission."
                ),
            )
        return current_user

    return _guard


# Pre-bound route dependencies matching PRD_NEXTGEN_CHATBOT.md §6
require_chat = require_permission("chat")
require_view_documents = require_permission("view_documents")
require_manage_documents = require_permission("manage_documents")
require_manage_sources = require_permission("manage_sources")
require_manage_users = require_permission("manage_users")
require_view_audit = require_permission("view_audit")
require_manage_websites = require_permission("manage_websites")
require_manage_api_keys = require_permission("manage_api_keys")
require_manage_companies = require_permission("manage_companies")
