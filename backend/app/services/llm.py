"""Cloud / Hybrid LLM provider adapter with deterministic offline test fallback.

Supports OpenAI, Gemini, Groq, and local Ollama via `httpx` when credentials
are configured and `app_env != "test"`. In `test` mode or when no key is
configured, provides a clean deterministic local fallback so tests and offline
demos always succeed reliably without external network calls.
"""

from __future__ import annotations

from typing import Protocol

import httpx

from app.core.config import Settings, get_settings


class LLMClientProtocol(Protocol):
    is_live: bool

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> str: ...


class DeterministicFallbackLLM:
    """Offline zero-network fallback used in tests and keyless local demos."""

    is_live: bool = False

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> str:
        _ = (system_prompt, temperature)
        cleaned = user_prompt.strip()
        if not cleaned:
            return "Hello! I am NexusIQ. Ask me about your documents or connected data sources."
        return (
            "Hello! I am NexusIQ, your multi-agent enterprise assistant. "
            "I can search your uploaded documents, run guarded SQL analytics, "
            "or combine both in multi-hop workflows."
        )


class OpenAICompatibleLLM:
    """OpenAI & Groq chat completions adapter (`/chat/completions`)."""

    is_live: bool = True

    def __init__(self, *, api_key: str, model: str, base_url: str) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> str:
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(
                f"{self._base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model,
                    "temperature": temperature,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
        return str(data["choices"][0]["message"]["content"]).strip()


class GeminiLLM:
    """Google Gemini `generateContent` REST adapter."""

    is_live: bool = True

    def __init__(self, *, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent?key={self._api_key}"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": temperature},
        }
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(str(p.get("text", "")) for p in parts).strip()


class OllamaLLM:
    """Local offline Ollama `/api/chat` adapter."""

    is_live: bool = True

    def __init__(self, *, base_url: str, model: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> str:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{self._base_url}/api/chat",
                json={
                    "model": self._model,
                    "stream": False,
                    "options": {"temperature": temperature},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
        return str(data["message"]["content"]).strip()


def get_llm_client(settings: Settings | None = None) -> LLMClientProtocol:
    """Resolve the active LLM provider or return the deterministic offline fallback."""
    cfg = settings or get_settings()

    if cfg.app_env == "test":
        return DeterministicFallbackLLM()

    if cfg.llm_provider == "openai":
        key = cfg.openai_api_key.get_secret_value().strip()
        if key:
            return OpenAICompatibleLLM(
                api_key=key,
                model=cfg.openai_chat_model,
                base_url="https://api.openai.com/v1",
            )

    if cfg.llm_provider == "groq":
        key = cfg.groq_api_key.get_secret_value().strip()
        if key:
            return OpenAICompatibleLLM(
                api_key=key,
                model=cfg.groq_chat_model,
                base_url="https://api.groq.com/openai/v1",
            )

    if cfg.llm_provider == "gemini":
        key = cfg.gemini_api_key.get_secret_value().strip()
        if key:
            return GeminiLLM(api_key=key, model=cfg.gemini_chat_model)

    if cfg.llm_provider == "ollama" and cfg.ollama_base_url.strip():
        return OllamaLLM(base_url=cfg.ollama_base_url, model=cfg.ollama_chat_model)

    return DeterministicFallbackLLM()
