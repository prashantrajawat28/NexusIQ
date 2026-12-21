"""Cloud / Hybrid LLM provider adapter with dynamic Gemini model discovery.

Supports OpenAI, Gemini, Groq, and local Ollama via `httpx` when credentials
are configured and `app_env != "test"`. For Gemini, automatically discovers
live models via `GET /v1beta/models` (cached with TTL) so deprecated model IDs
never cause 404 outages. In `test` mode or when no key is configured, provides
a clean deterministic local fallback.
"""

from __future__ import annotations

import hashlib
import logging
import time
from typing import Protocol

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import sanitize_error

_LOGGER = logging.getLogger(__name__)

_MODEL_CACHE_TTL_SECONDS = 3600.0
_GEMINI_MODEL_CACHE: dict[tuple[str, str], tuple[float, list[str]]] = {}

_GEMINI_CHAT_PRIORITY: tuple[str, ...] = (
    "gemini-3.1-flash-lite",
    "gemini-flash-latest",
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-flash-lite-latest",
)

_EXCLUDED_CHAT_TOKENS: tuple[str, ...] = (
    "image",
    "tts",
    "audio",
    "robotics",
    "computer-use",
    "embedding",
    "aqa",
    "imagen",
    "veo",
)


def _api_key_fingerprint(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]


def clear_gemini_model_cache() -> None:
    """Clear cached Gemini model discovery entries (useful in tests)."""
    _GEMINI_MODEL_CACHE.clear()


def discover_gemini_models(
    api_key: str,
    *,
    method: str = "generateContent",
    force_refresh: bool = False,
) -> list[str]:
    """Query `GET /v1beta/models` and return active model IDs supporting `method`."""
    cache_key = (_api_key_fingerprint(api_key), method)
    now = time.monotonic()
    if not force_refresh and cache_key in _GEMINI_MODEL_CACHE:
        cached_at, cached_models = _GEMINI_MODEL_CACHE[cache_key]
        if now - cached_at < _MODEL_CACHE_TTL_SECONDS:
            return list(cached_models)

    url = "https://generativelanguage.googleapis.com/v1beta/models"
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(url, headers={"x-goog-api-key": api_key})
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        _LOGGER.warning("Gemini model discovery failed (%s); keeping configured model.", sanitize_error(exc))
        return []

    discovered: list[str] = []
    for item in data.get("models") or []:
        methods = item.get("supportedGenerationMethods") or []
        if method not in methods:
            continue
        raw_name = str(item.get("name") or "").strip()
        model_id = raw_name.removeprefix("models/")
        if model_id:
            discovered.append(model_id)

    _GEMINI_MODEL_CACHE[cache_key] = (now, discovered)
    _LOGGER.info(
        "Discovered %d active Gemini model(s) for '%s' (sample: %s).",
        len(discovered),
        method,
        ", ".join(discovered[:5]) or "none",
    )
    return list(discovered)


def select_best_gemini_model(
    preferred: str,
    available: list[str],
    *,
    priority_order: tuple[str, ...] = _GEMINI_CHAT_PRIORITY,
    exclude_tokens: tuple[str, ...] = _EXCLUDED_CHAT_TOKENS,
) -> str:
    """Pick the configured model if active, else the highest-priority live Gemini model."""
    pref_clean = preferred.strip().removeprefix("models/")
    if not available:
        return pref_clean

    if pref_clean in available:
        return pref_clean

    for candidate in priority_order:
        if candidate in available:
            _LOGGER.warning(
                "Configured Gemini model '%s' is not active on this API key; auto-selected '%s'.",
                pref_clean,
                candidate,
            )
            return candidate

    # Fallback: first active flash text model, then any active gemini text model
    for model_id in available:
        lower = model_id.lower()
        if "flash" in lower and not any(tok in lower for tok in exclude_tokens):
            _LOGGER.warning(
                "Configured Gemini model '%s' unavailable; auto-selected active flash model '%s'.",
                pref_clean,
                model_id,
            )
            return model_id

    for model_id in available:
        lower = model_id.lower()
        if "gemini" in lower and not any(tok in lower for tok in exclude_tokens):
            _LOGGER.warning(
                "Configured Gemini model '%s' unavailable; auto-selected active model '%s'.",
                pref_clean,
                model_id,
            )
            return model_id

    return available[0]


class LLMClientProtocol(Protocol):
    is_live: bool
    provider_name: str
    model_name: str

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
    provider_name: str = "offline_fallback"
    model_name: str = "deterministic-local"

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

    def __init__(self, *, api_key: str, model: str, base_url: str, provider_name: str = "openai") -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self.provider_name = provider_name
        self.model_name = model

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
    """Google Gemini `generateContent` REST adapter with live model auto-discovery."""

    is_live: bool = True
    provider_name: str = "gemini"

    def __init__(self, *, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._configured_model = model.strip().removeprefix("models/")
        self._model = self._configured_model
        self.model_name = self._model

    def _call_model(
        self,
        *,
        model_id: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
    ) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_id}:generateContent"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": temperature},
        }
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(
                url,
                headers={"x-goog-api-key": self._api_key},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(str(p.get("text", "")) for p in parts).strip()

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> str:
        # Step 1: Discover active models (cached 1h) and pick the best live match
        available = discover_gemini_models(self._api_key, method="generateContent")
        chosen = select_best_gemini_model(self._model, available)
        self._model = chosen
        self.model_name = chosen

        try:
            result = self._call_model(
                model_id=chosen,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
            )
            _LOGGER.info("Gemini call succeeded using model '%s'.", chosen)
            return result
        except httpx.HTTPStatusError as exc:
            # Step 2: On 404 (deprecated), 429 (rate limit), or 5xx (temporary high demand/overload),
            # refresh models & automatically fail over to the next active Gemini model.
            if exc.response.status_code not in {404, 429, 500, 502, 503, 504}:
                raise
            _LOGGER.warning(
                "Gemini model '%s' returned HTTP %d (%s); failing over to next active model.",
                chosen,
                exc.response.status_code,
                sanitize_error(exc),
            )
            refreshed = discover_gemini_models(
                self._api_key,
                method="generateContent",
                force_refresh=True,
            )
            tried = {chosen}
            last_exc: Exception = exc
            for _attempt in range(2):
                candidates = [m for m in refreshed if m not in tried]
                if not candidates:
                    break
                fallback_model = select_best_gemini_model(
                    "",
                    candidates,
                    priority_order=_GEMINI_CHAT_PRIORITY,
                )
                tried.add(fallback_model)
                try:
                    self._model = fallback_model
                    self.model_name = fallback_model
                    result = self._call_model(
                        model_id=fallback_model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        temperature=temperature,
                    )
                    _LOGGER.info("Gemini failover succeeded using model '%s'.", fallback_model)
                    return result
                except httpx.HTTPStatusError as retry_exc:
                    last_exc = retry_exc
                    if retry_exc.response.status_code not in {404, 429, 500, 502, 503, 504}:
                        raise
                    _LOGGER.warning(
                        "Gemini failover model '%s' also returned HTTP %d; trying next candidate.",
                        fallback_model,
                        retry_exc.response.status_code,
                    )
            raise last_exc


class OllamaLLM:
    """Local offline Ollama `/api/chat` adapter."""

    is_live: bool = True
    provider_name: str = "ollama"

    def __init__(self, *, base_url: str, model: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self.model_name = model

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
                provider_name="openai",
            )

    if cfg.llm_provider == "groq":
        key = cfg.groq_api_key.get_secret_value().strip()
        if key:
            return OpenAICompatibleLLM(
                api_key=key,
                model=cfg.groq_chat_model,
                base_url="https://api.groq.com/openai/v1",
                provider_name="groq",
            )

    if cfg.llm_provider == "gemini":
        key = cfg.gemini_api_key.get_secret_value().strip()
        if key:
            return GeminiLLM(api_key=key, model=cfg.gemini_chat_model)

    if cfg.llm_provider == "ollama" and cfg.ollama_base_url.strip():
        return OllamaLLM(base_url=cfg.ollama_base_url, model=cfg.ollama_chat_model)

    return DeterministicFallbackLLM()
