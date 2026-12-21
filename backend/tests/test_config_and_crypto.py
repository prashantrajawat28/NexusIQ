"""Unit tests for Cloud/Hybrid Settings invariants and Fernet SecretVault."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.crypto import (
    SecretVault,
    VaultDecryptionError,
    generate_fernet_key,
    mask_hint,
)


def test_cors_parses_comma_separated_and_json() -> None:
    s1 = Settings(
        _env_file=None,
        cors_origins="http://localhost:5173, https://app.nexusiq.ai",
    )
    assert s1.cors_origins == ["http://localhost:5173", "https://app.nexusiq.ai"]

    s2 = Settings(
        _env_file=None,
        cors_origins='["http://localhost:3000","https://portal.nexusiq.ai"]',
    )
    assert s2.cors_origins == ["http://localhost:3000", "https://portal.nexusiq.ai"]


def test_wildcard_cors_rejected() -> None:
    with pytest.raises(ValidationError, match="Wildcard"):
        Settings(_env_file=None, cors_origins="http://localhost:5173,*")


def test_production_enforces_strong_secrets_and_secure_cookies() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(_env_file=None, app_env="production", cookie_secure=True)

    with pytest.raises(ValidationError, match="APP_ENCRYPTION_KEY"):
        Settings(
            _env_file=None,
            app_env="production",
            jwt_secret_key="a" * 40,
            app_encryption_key="",
            cookie_secure=True,
        )

    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        Settings(
            _env_file=None,
            app_env="production",
            jwt_secret_key="a" * 40,
            app_encryption_key=generate_fernet_key(),
            cookie_secure=False,
        )


def test_public_runtime_summary_never_leaks_api_keys() -> None:
    settings = Settings(
        _env_file=None,
        runtime_profile="cloud_hybrid",
        llm_provider="gemini",
        gemini_api_key="AIza-super-secret-value",
    )
    summary = settings.public_runtime_summary()
    assert summary["runtime_profile"] == "cloud_hybrid"
    assert summary["llm_provider"] == "gemini"
    assert summary["llm_configured"] is True
    assert "AIza-super-secret-value" not in str(summary)


def test_fernet_vault_roundtrip_and_tamper_detection() -> None:
    key_a = generate_fernet_key().encode("ascii")
    key_b = generate_fernet_key().encode("ascii")
    vault_a = SecretVault(key_a)
    vault_b = SecretVault(key_b)

    payload = {"host": "erp.internal", "password": "top-secret-db-password"}
    token = vault_a.encrypt_json(payload)
    assert "top-secret-db-password" not in token
    assert vault_a.decrypt_json(token) == payload

    with pytest.raises(VaultDecryptionError):
        vault_b.decrypt_json(token)


def test_mask_hint_formats_safely() -> None:
    assert mask_hint("pg_secret_token_9a") == "pg••••••••9a"
    assert mask_hint("abc") == "••••••••"
    assert mask_hint("") == "••••••••"
