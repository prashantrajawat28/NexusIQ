"""Authentication routes: Argon2id login, rotating httpOnly refresh cookie,
logout, profile inspection/update, and password rotation.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import (
    AuthMeResponse,
    ChangePasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    TokenResponse,
)
from app.core.config import Settings, get_settings
from app.core.permissions import get_current_user, permissions_for_role
from app.core.rate_limit import ARGON2_SEMAPHORE, enforce_rate_limit
from app.core.security import (
    RefreshTokenReplayError,
    TokenError,
    create_access_token,
    hash_password,
    issue_refresh_token,
    password_needs_rehash,
    revoke_all_user_tokens,
    revoke_refresh_token,
    rotate_refresh_token,
    verify_password,
)
from app.db.session import get_db
from app.db.tables import Company, User
from app.services.audit import extract_client_ip, record_audit_event

router = APIRouter(prefix="/auth", tags=["auth"])


def _to_auth_me(user: User) -> AuthMeResponse:
    return AuthMeResponse(
        id=user.id,
        company_id=user.company_id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,  # type: ignore[arg-type]
        is_active=user.is_active,
        must_change_password=bool(user.must_change_password),
        created_at=user.created_at,
        updated_at=user.updated_at,
        permissions=permissions_for_role(user.role),
    )


def _set_refresh_cookie(response: Response, raw_token: str, settings: Settings) -> None:
    """Attach the opaque refresh token inside an httpOnly cookie."""
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_expire_days * 86400,
        path=settings.cookie_path,
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=settings.cookie_path,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )


def _build_token_response(user: User, settings: Settings) -> TokenResponse:
    access_token = create_access_token(
        user_id=user.id,
        company_id=user.company_id,
        role=user.role,
        settings=settings,
    )
    return TokenResponse(
        access_token=access_token,
        expires_in_seconds=settings.jwt_access_token_expire_minutes * 60,
        user=_to_auth_me(user),
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate email + Argon2id password, mint access JWT + httpOnly refresh cookie."""
    settings = get_settings()
    client_ip = extract_client_ip(request) or "unknown"
    if settings.app_env != "test":
        enforce_rate_limit(
            bucket=f"login:{client_ip}",
            limit_per_minute=20,
            detail="Too many login attempts. Please wait a minute and try again.",
        )

    normalized_email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))

    with ARGON2_SEMAPHORE:
        valid_pw = user is not None and verify_password(payload.password, user.password_hash)

    if not valid_pw or user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is deactivated.",
        )

    company = db.scalar(select(Company).where(Company.company_id == user.company_id))
    if company is None or company.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant company is suspended.",
        )

    # Seamlessly upgrade stored Argon2id hash if cost parameters changed.
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    raw_refresh, _ = issue_refresh_token(db, user_id=user.id, settings=settings)
    record_audit_event(
        db,
        company_id=user.company_id,
        actor_user_id=user.id,
        actor_email=user.email,
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()

    _set_refresh_cookie(response, raw_refresh, settings)
    return _build_token_response(user, settings)


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Rotate the httpOnly refresh cookie; revoke entire token family on replay."""
    settings = get_settings()
    raw_cookie = request.cookies.get(settings.refresh_cookie_name)
    if not raw_cookie:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token cookie.",
        )

    try:
        user, new_raw_refresh, _ = rotate_refresh_token(
            db, raw_token=raw_cookie, settings=settings
        )
    except (RefreshTokenReplayError, TokenError) as exc:
        err_response = JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": str(exc)},
        )
        _clear_refresh_cookie(err_response, settings)
        return err_response  # type: ignore[return-value]

    _set_refresh_cookie(response, new_raw_refresh, settings)
    return _build_token_response(user, settings)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Revoke the current refresh token cookie and record an audit receipt."""
    settings = get_settings()
    raw_cookie = request.cookies.get(settings.refresh_cookie_name)
    if raw_cookie:
        revoke_refresh_token(db, raw_token=raw_cookie)

    record_audit_event(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_email=current_user.email,
        action="auth.logout",
        resource_type="user",
        resource_id=str(current_user.id),
        ip_address=extract_client_ip(request),
    )

    _clear_refresh_cookie(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=AuthMeResponse)
def get_me(current_user: User = Depends(get_current_user)) -> AuthMeResponse:
    """Return the authenticated user's profile and active RBAC permissions."""
    return _to_auth_me(current_user)


@router.patch("/me", response_model=AuthMeResponse)
def update_me(
    payload: ProfileUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthMeResponse:
    """Update safe self-profile fields only (role/company/status are immutable here)."""
    current_user.full_name = payload.full_name.strip()
    record_audit_event(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_email=current_user.email,
        action="auth.profile.update",
        resource_type="user",
        resource_id=str(current_user.id),
        details={"full_name": current_user.full_name},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(current_user)
    return _to_auth_me(current_user)


@router.post("/change-password", response_model=TokenResponse)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Verify current password, rotate Argon2id hash, and revoke all prior sessions."""
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from your current temporary password.",
        )

    settings = get_settings()
    current_user.password_hash = hash_password(payload.new_password)
    current_user.must_change_password = False
    revoked_count = revoke_all_user_tokens(db, user_id=current_user.id)
    new_raw_refresh, _ = issue_refresh_token(db, user_id=current_user.id, settings=settings)

    record_audit_event(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_email=current_user.email,
        action="auth.password.change",
        resource_type="user",
        resource_id=str(current_user.id),
        details={"revoked_sessions": revoked_count},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(current_user)

    _set_refresh_cookie(response, new_raw_refresh, settings)
    return _build_token_response(current_user, settings)
