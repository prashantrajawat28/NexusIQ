"""Application settings loaded from environment / .env via Pydantic Settings v2.

Defaults to the Cloud / Hybrid API Profile (local Postgres + OpenAI/Gemini/Groq
via .env) with a 1-switch toggle to 100% offline Ollama.
"""

from __future__ import annotations

import base64
import hashlib
import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

AppEnv = Literal["development", "test", "staging", "production"]
RuntimeProfile = Literal["cloud_hybrid", "local_offline", "enterprise"]
LLMProvider = Literal["openai", "gemini", "groq", "ollama"]
EmbeddingProvider = Literal["openai", "gemini", "bge_m3", "local_hash"]
OCRProvider = Literal["gemini_vision", "tesseract", "none"]
RerankerProvider = Literal["bge_reranker", "cohere", "none"]
CookieSameSite = Literal["lax", "strict", "none"]

_DEV_DEFAULT_JWT = "dev-only-change-me-to-a-32-plus-byte-secret-key"


def _derive_dev_fernet_key(seed: str) -> str:
    """Derive a deterministic Fernet key for local development/test only."""
    digest = hashlib.sha256(f"nexusiq-dev-fernet:{seed}".encode()).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Environment & API Server ---
    app_env: AppEnv = "development"
    app_name: str = "NexusIQ Control Plane"
    app_version: str = "2.1.0"
    api_host: str = "0.0.0.0"
    api_port: int = 8088
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5179", "http://127.0.0.1:5179"]
    )

    # --- Control Plane Database & Local Storage ---
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5433/nexusiq"
    db_schema: str = "app_meta"
    db_echo: bool = False
    data_dir: str = "data"
    max_upload_size_mb: int = Field(default=50, ge=1, le=500)
    worker_heartbeat_timeout_seconds: int = Field(default=120, ge=10, le=3600)

    # --- Zero-Trust Auth & Encryption ---
    jwt_secret_key: SecretStr = SecretStr(_DEV_DEFAULT_JWT)
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=15, ge=1, le=1440)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)
    refresh_cookie_name: str = "nexusiq_refresh_token"
    cookie_secure: bool = False
    cookie_samesite: CookieSameSite = "lax"
    cookie_path: str = "/auth"
    app_encryption_key: SecretStr = SecretStr("")

    # --- Runtime & Model Provider Adapters (Cloud / Hybrid Default) ---
    runtime_profile: RuntimeProfile = "cloud_hybrid"
    llm_provider: LLMProvider = "openai"
    embedding_provider: EmbeddingProvider = "openai"
    ocr_provider: OCRProvider = "gemini_vision"
    reranker_provider: RerankerProvider = "bge_reranker"
    presidio_enabled: bool = True

    # Cloud Provider API Keys & Model Names
    openai_api_key: SecretStr = SecretStr("")
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    gemini_api_key: SecretStr = SecretStr("")
    gemini_chat_model: str = "gemini-3.1-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"

    groq_api_key: SecretStr = SecretStr("")
    groq_chat_model: str = "llama-3.3-70b-versatile"

    # Offline Fallback (Ollama)
    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "qwen2.5:14b"

    # --- Bootstrap Seed Defaults ---
    bootstrap_company_id: str = "nexusiq-default"
    bootstrap_company_name: str = "NexusIQ Default"
    bootstrap_admin_email: str = "admin@nexusiq.local"
    bootstrap_admin_name: str = "Platform Super Admin"
    bootstrap_admin_password: SecretStr = SecretStr("ChangeMeNow!123")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if not isinstance(parsed, list):
                    raise ValueError("CORS_ORIGINS JSON value must be a list of strings.")
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [item.strip() for item in stripped.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        raise ValueError("CORS_ORIGINS must be a comma-separated string or list of origins.")

    @model_validator(mode="after")
    def _enforce_zero_trust_invariants(self) -> Settings:
        # Never allow wildcard CORS when credentials/cookies are sent.
        if any(origin == "*" for origin in self.cors_origins):
            raise ValueError("Wildcard '*' is forbidden in CORS_ORIGINS; declare explicit origins.")

        jwt_raw = self.jwt_secret_key.get_secret_value()
        if len(jwt_raw) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters long.")

        enc_raw = self.app_encryption_key.get_secret_value().strip()
        if self.app_env in {"staging", "production"}:
            if jwt_raw == _DEV_DEFAULT_JWT:
                raise ValueError("JWT_SECRET_KEY must be overridden outside development/test.")
            if not enc_raw:
                raise ValueError("APP_ENCRYPTION_KEY is mandatory in staging/production.")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in staging/production.")

        return self

    def effective_fernet_key(self) -> bytes:
        """Return configured Fernet key, or derive a dev-only key in development/test."""
        configured = self.app_encryption_key.get_secret_value().strip()
        if configured:
            return configured.encode("ascii")
        if self.app_env in {"development", "test"}:
            return _derive_dev_fernet_key(self.jwt_secret_key.get_secret_value()).encode("ascii")
        raise RuntimeError("APP_ENCRYPTION_KEY is not configured.")

    def active_llm_key_configured(self) -> bool:
        """Report whether credentials exist for the selected LLM_PROVIDER (without leaking secrets)."""
        if self.llm_provider == "openai":
            return bool(self.openai_api_key.get_secret_value().strip())
        if self.llm_provider == "gemini":
            return bool(self.gemini_api_key.get_secret_value().strip())
        if self.llm_provider == "groq":
            return bool(self.groq_api_key.get_secret_value().strip())
        return bool(self.ollama_base_url.strip())

    def public_runtime_summary(self) -> dict[str, object]:
        """Safe runtime metadata returned by GET /health (zero secret exposure)."""
        return {
            "app_env": self.app_env,
            "version": self.app_version,
            "runtime_profile": self.runtime_profile,
            "llm_provider": self.llm_provider,
            "llm_configured": self.active_llm_key_configured(),
            "embedding_provider": self.embedding_provider,
            "ocr_provider": self.ocr_provider,
            "reranker_provider": self.reranker_provider,
            "presidio_enabled": self.presidio_enabled,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached singleton settings loader (clear cache in tests when mutating env)."""
    return Settings()
