"""Zero-trust authentication primitives: Argon2id, JWT access tokens, and
rotating SHA-256 refresh tokens with token-family replay detection.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from jwt import InvalidTokenError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.base import utc_now
from app.db.tables import Company, RefreshToken, User

# OWASP-aligned Argon2id parameters: memory-hard (64 MiB), GPU/ASIC resistant.
_PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=2,
)


class AuthError(Exception):
    """Base authentication error."""


class TokenError(AuthError):
    """Invalid, malformed, or expired JWT / refresh token."""


class RefreshTokenReplayError(AuthError):
    """Raised when a previously rotated/revoked refresh token is replayed."""


def _as_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g. SQLite test driver) to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


# ---------------------------------------------------------------------------
# Password Hashing (Argon2id)
# ---------------------------------------------------------------------------

def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    try:
        return _PASSWORD_HASHER.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Return True if stored hash uses outdated Argon2 parameters."""
    try:
        return _PASSWORD_HASHER.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


# ---------------------------------------------------------------------------
# JWT Access Tokens (Short-Lived Bearer Tokens)
# ---------------------------------------------------------------------------

def create_access_token(
    *,
    user_id: int,
    company_id: str,
    role: str,
    settings: Settings | None = None,
) -> str:
    """Mint a short-lived signed JWT access token."""
    cfg = settings or get_settings()
    now = utc_now()
    expires = now + timedelta(minutes=cfg.jwt_access_token_expire_minutes)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "company_id": company_id,
        "role": role,
        "type": "access",
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
    }
    return jwt.encode(
        payload,
        cfg.jwt_secret_key.get_secret_value(),
        algorithm=cfg.jwt_algorithm,
    )


def decode_access_token(token: str, settings: Settings | None = None) -> dict[str, Any]:
    """Validate JWT signature, expiry, algorithm allowlist, and token type."""
    cfg = settings or get_settings()
    try:
        payload = jwt.decode(
            token,
            cfg.jwt_secret_key.get_secret_value(),
            algorithms=[cfg.jwt_algorithm],
            options={"require": ["sub", "exp", "iat", "type", "company_id", "role"]},
        )
    except InvalidTokenError as exc:
        raise TokenError("Invalid or expired access token.") from exc

    if payload.get("type") != "access":
        raise TokenError("Token is not a valid access token.")
    return payload


# ---------------------------------------------------------------------------
# Opaque Refresh Tokens (SHA-256 Stored + Rotation + Replay Detection)
# ---------------------------------------------------------------------------

def generate_refresh_token() -> str:
    """Generate a high-entropy 384-bit opaque refresh token for httpOnly cookies."""
    return secrets.token_urlsafe(48)


def hash_token(raw_token: str) -> str:
    """Return the hex SHA-256 digest of a refresh token or API key."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_refresh_token(
    db: Session,
    *,
    user_id: int,
    family_id: str | None = None,
    settings: Settings | None = None,
) -> tuple[str, RefreshToken]:
    """Create and persist a new SHA-256 hashed refresh token row (caller commits)."""
    cfg = settings or get_settings()
    raw_token = generate_refresh_token()
    now = utc_now()
    row = RefreshToken(
        user_id=user_id,
        family_id=family_id or uuid.uuid4().hex,
        token_hash=hash_token(raw_token),
        expires_at=now + timedelta(days=cfg.refresh_token_expire_days),
        revoked_at=None,
        replaced_by_id=None,
        created_at=now,
    )
    db.add(row)
    db.flush()
    return raw_token, row


def revoke_token_family(db: Session, *, family_id: str) -> int:
    """Revoke every active refresh token in a compromised token family."""
    now = utc_now()
    result = db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    return int(result.rowcount or 0)


def revoke_all_user_tokens(db: Session, *, user_id: int) -> int:
    """Revoke all active refresh sessions for a user (password change / deactivation)."""
    now = utc_now()
    result = db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    return int(result.rowcount or 0)


def revoke_refresh_token(db: Session, *, raw_token: str) -> bool:
    """Revoke a single refresh token on explicit logout."""
    digest = hash_token(raw_token)
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == digest))
    if row is None or row.revoked_at is not None:
        return False
    row.revoked_at = utc_now()
    db.commit()
    return True


def rotate_refresh_token(
    db: Session,
    *,
    raw_token: str,
    settings: Settings | None = None,
) -> tuple[User, str, RefreshToken]:
    """Validate and rotate a refresh token with strict replay-attack revocation.

    If a previously revoked/rotated token is presented again, the entire
    `family_id` is immediately revoked so both attacker and victim must re-login.
    """
    digest = hash_token(raw_token)
    existing = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == digest))
    if existing is None:
        raise TokenError("Refresh token not recognized.")

    now = utc_now()
    if existing.revoked_at is not None:
        # Replay detected! Kill the entire token family immediately.
        revoke_token_family(db, family_id=existing.family_id)
        db.commit()
        raise RefreshTokenReplayError(
            "Refresh token reuse detected; session family has been revoked."
        )

    if _as_utc(existing.expires_at) <= now:
        existing.revoked_at = now
        db.commit()
        raise TokenError("Refresh token has expired.")

    user = db.get(User, existing.user_id)
    if user is None or not user.is_active:
        revoke_token_family(db, family_id=existing.family_id)
        db.commit()
        raise TokenError("User account is inactive.")

    company = db.scalar(select(Company).where(Company.company_id == user.company_id))
    if company is None or company.status != "active":
        revoke_token_family(db, family_id=existing.family_id)
        db.commit()
        raise TokenError("Tenant company is suspended.")

    new_raw, new_row = issue_refresh_token(
        db,
        user_id=user.id,
        family_id=existing.family_id,
        settings=settings,
    )
    existing.revoked_at = now
    existing.replaced_by_id = new_row.id
    db.commit()
    db.refresh(new_row)
    return user, new_raw, new_row
