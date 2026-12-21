"""Fernet encryption-at-rest vault (AES-128-CBC + HMAC-SHA256) for NexusIQ secrets.

Used to protect external database passwords and API bearer tokens in
`app_meta.source_credentials` so raw secrets are never stored in plaintext,
returned in API responses, or injected into LLM prompts.
"""

from __future__ import annotations

import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import Settings, get_settings


class VaultError(RuntimeError):
    """Base error raised by SecretVault operations."""


class VaultDecryptionError(VaultError):
    """Raised when ciphertext is corrupted or encrypted with a different key."""


class SecretVault:
    """Thin wrapper around cryptography.fernet.Fernet with JSON & masking helpers."""

    def __init__(self, key: bytes) -> None:
        try:
            self._fernet = Fernet(key)
        except Exception as exc:
            raise VaultError(
                "Invalid APP_ENCRYPTION_KEY: expected a 32-byte url-safe base64 Fernet key."
            ) from exc

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> SecretVault:
        active_settings = settings or get_settings()
        return cls(active_settings.effective_fernet_key())

    def encrypt_text(self, plaintext: str) -> str:
        """Encrypt a UTF-8 string into an authenticated Fernet token."""
        token = self._fernet.encrypt(plaintext.encode("utf-8"))
        return token.decode("ascii")

    def decrypt_text(self, ciphertext: str) -> str:
        """Decrypt an authenticated Fernet token back into UTF-8 text."""
        try:
            plaintext = self._fernet.decrypt(ciphertext.encode("ascii"))
            return plaintext.decode("utf-8")
        except InvalidToken as exc:
            raise VaultDecryptionError("Failed to decrypt secret: invalid token or key.") from exc

    def encrypt_json(self, payload: dict[str, Any]) -> str:
        """Serialize a credential dictionary and encrypt it at rest."""
        serialized = json.dumps(payload, separators=(",", ":"), sort_keys=True)
        return self.encrypt_text(serialized)

    def decrypt_json(self, ciphertext: str) -> dict[str, Any]:
        """Decrypt and deserialize a stored credential dictionary."""
        raw = self.decrypt_text(ciphertext)
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise VaultDecryptionError("Decrypted vault payload is not a JSON object.")
        return data


def mask_hint(secret: str, prefix_len: int = 2, suffix_len: int = 2) -> str:
    """Return a non-sensitive UI hint (e.g., 'pg••••••••9a') for audit/admin screens."""
    cleaned = secret.strip()
    if not cleaned:
        return "••••••••"
    if len(cleaned) <= prefix_len + suffix_len:
        return "•" * 8
    return f"{cleaned[:prefix_len]}{'•' * 8}{cleaned[-suffix_len:]}"


def generate_fernet_key() -> str:
    """Generate a fresh url-safe base64 Fernet key for APP_ENCRYPTION_KEY."""
    return Fernet.generate_key().decode("ascii")
