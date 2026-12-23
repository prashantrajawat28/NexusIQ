"""Cloud / Hybrid LLM provider adapter with Gemini Interactions API & Decisions API.

Supports OpenAI, Gemini, Groq, and local Ollama via `httpx` when credentials
are configured and `app_env != "test"`. For Gemini:
  - Uses the modern **Interactions API** (`POST /v1/interactions`, `store=False`)
    with dynamic model discovery (`GET /v1beta/models`, 1h TTL cache), automatic
    `404/429/5xx` failover, and fallback to legacy `:generateContent` if needed.
  - Exposes the **Decisions API** (`POST /v1beta/decisions`, `gemini-decision-2`)
    for zero-output-token calibrated groundedness verification in CRAG.
  - Tracks exact token usage (`total_input_tokens`, `total_output_tokens`,
    `total_tokens`) and provides `count_tokens()` via `:countTokens`.
"""

from __future__ import annotations

import hashlib
import logging
import time
from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import sanitize_error

_LOGGER = logging.getLogger(__name__)

_MODEL_CACHE_TTL_SECONDS = 3600.0
_GEMINI_MODEL_CACHE: dict[tuple[str, str], tuple[float, list[str]]] = {}

# Current non-deprecated Gemini model priority (never prefer legacy 2.5/2.0/1.5)
_GEMINI_CHAT_PRIORITY: tuple[str, ...] = (
    "gemini-4-hydrogen",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-flash-latest",
    "gemini-3.5-flash",
    "gemini-4-neon",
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
    "lyria",
    "transcribe",
    "decision",
    "genie",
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

    for model_id in available:
        lower = model_id.lower()
        if ("flash" in lower or "hydrogen" in lower) and not any(tok in lower for tok in exclude_tokens):
            _LOGGER.warning(
                "Configured Gemini model '%s' unavailable; auto-selected active model '%s'.",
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


def extract_interaction_text(data: dict[str, Any]) -> str:
    """Extract concatenated model text from a Gemini Interactions API response."""
    steps = data.get("steps") or []
    chunks: list[str] = []
    for step in steps:
        if not isinstance(step, dict):
            continue
        if step.get("type") != "model_output":
            continue
        for item in step.get("content") or []:
            if isinstance(item, dict) and item.get("type") == "text":
                text_val = str(item.get("text") or "")
                if text_val:
                    chunks.append(text_val)
    if chunks:
        return "".join(chunks).strip()
    # Fallback for older/alternate outputs shape
    for out in data.get("outputs") or []:
        if isinstance(out, dict) and out.get("type") == "text":
            chunks.append(str(out.get("text") or ""))
    return "".join(chunks).strip()


class LLMClientProtocol(Protocol):
    is_live: bool
    provider_name: str
    model_name: str
    api_surface: str
    last_usage: dict[str, int]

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
    api_surface: str = "offline"

    def __init__(self) -> None:
        self.last_usage: dict[str, int] = {}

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
    api_surface: str = "chat_completions"

    def __init__(self, *, api_key: str, model: str, base_url: str, provider_name: str = "openai") -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self.provider_name = provider_name
        self.model_name = model
        self.last_usage: dict[str, int] = {}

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
        usage = data.get("usage") or {}
        self.last_usage = {
            "input_tokens": int(usage.get("prompt_tokens") or 0),
            "output_tokens": int(usage.get("completion_tokens") or 0),
            "total_tokens": int(usage.get("total_tokens") or 0),
        }
        return str(data["choices"][0]["message"]["content"]).strip()


class GeminiLLM:
    """Google Gemini Interactions API + Decisions API + CountTokens adapter."""

    is_live: bool = True
    provider_name: str = "gemini"

    def __init__(self, *, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._configured_model = model.strip().removeprefix("models/")
        self._model = self._configured_model
        self.model_name = self._model
        self.api_surface: str = "interactions"
        self.last_usage: dict[str, int] = {}

    def _call_interactions(
        self,
        *,
        model_id: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
    ) -> str:
        """Call modern `POST /v1/interactions` (`store=False` for enterprise privacy)."""
        url = "https://generativelanguage.googleapis.com/v1/interactions"
        payload = {
            "model": model_id,
            "input": user_prompt,
            "system_instruction": system_prompt,
            "generation_config": {"temperature": temperature},
            "store": False,
        }
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(
                url,
                headers={"x-goog-api-key": self._api_key},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        usage = data.get("usage") or {}
        self.last_usage = {
            "input_tokens": int(usage.get("total_input_tokens") or 0),
            "output_tokens": int(usage.get("total_output_tokens") or 0),
            "total_tokens": int(usage.get("total_tokens") or 0),
        }
        self.api_surface = "interactions"
        text = extract_interaction_text(data)
        if not text:
            raise ValueError("Interactions API returned empty model_output text.")
        return text

    def _call_generate_content(
        self,
        *,
        model_id: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
    ) -> str:
        """Fallback to `POST /v1beta/models/{model}:generateContent` if needed."""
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

        usage = data.get("usageMetadata") or {}
        self.last_usage = {
            "input_tokens": int(usage.get("promptTokenCount") or 0),
            "output_tokens": int(usage.get("candidatesTokenCount") or 0),
            "total_tokens": int(usage.get("totalTokenCount") or 0),
        }
        self.api_surface = "generateContent"
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(str(p.get("text", "")) for p in parts).strip()

    def _call_model(
        self,
        *,
        model_id: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
    ) -> str:
        try:
            return self._call_interactions(
                model_id=model_id,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
            )
        except httpx.HTTPStatusError as exc:
            # If this specific model isn't enabled on /v1/interactions (400/404), fall back cleanly
            if exc.response.status_code in {400, 404}:
                _LOGGER.info(
                    "Interactions API returned HTTP %d for '%s'; falling back to generateContent.",
                    exc.response.status_code,
                    model_id,
                )
                return self._call_generate_content(
                    model_id=model_id,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                )
            raise

    def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> str:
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
            _LOGGER.info(
                "Gemini call succeeded: api=%s model='%s' tokens=%s",
                self.api_surface,
                chosen,
                self.last_usage or "n/a",
            )
            return result
        except (httpx.HTTPStatusError, httpx.TimeoutException, httpx.ConnectError) as exc:
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code not in {
                404,
                429,
                500,
                502,
                503,
                504,
            }:
                raise
            is_rate_limited = isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429
            _LOGGER.warning(
                "Gemini model '%s' failed (%s); failing over to next active model.",
                chosen,
                sanitize_error(exc),
            )
            if is_rate_limited:
                time.sleep(0.75)
            refreshed = discover_gemini_models(
                self._api_key,
                method="generateContent",
                force_refresh=isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 404,
            )
            tried = {chosen}
            last_exc: Exception = exc
            for attempt in range(2):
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
                    _LOGGER.info(
                        "Gemini failover succeeded: api=%s model='%s'",
                        self.api_surface,
                        fallback_model,
                    )
                    return result
                except (httpx.HTTPStatusError, httpx.TimeoutException, httpx.ConnectError) as retry_exc:
                    last_exc = retry_exc
                    if isinstance(retry_exc, httpx.HTTPStatusError) and retry_exc.response.status_code not in {
                        404,
                        429,
                        500,
                        502,
                        503,
                        504,
                    }:
                        raise
                    _LOGGER.warning(
                        "Gemini failover model '%s' also failed (%s); trying next candidate.",
                        fallback_model,
                        sanitize_error(retry_exc),
                    )
                    if isinstance(retry_exc, httpx.HTTPStatusError) and retry_exc.response.status_code == 429:
                        time.sleep(0.75 * (attempt + 1))
            raise last_exc

    def count_tokens(self, text: str) -> int | None:
        """Count prompt tokens via `POST /v1beta/models/{model}:countTokens`."""
        if not text.strip():
            return 0
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:countTokens"
        )
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    url,
                    headers={"x-goog-api-key": self._api_key},
                    json={"contents": [{"parts": [{"text": text}]}]},
                )
                resp.raise_for_status()
                return int(resp.json().get("totalTokens") or 0)
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            _LOGGER.debug("Gemini countTokens skipped: %s", sanitize_error(exc))
            return None

    def evaluate_groundedness_decision(
        self,
        *,
        question: str,
        candidate_answer: str,
        evidence_text: str,
    ) -> dict[str, Any] | None:
        """Run zero-output-token calibrated grounding check via `POST /v1beta/decisions`.

        Uses `gemini-decision-2` (with automatic fallback to `gemini-decision-1`).
        Returns `{"model": ..., "grounded_prob": float, "confidence": float}` or `None` on failure.
        """
        url = "https://generativelanguage.googleapis.com/v1beta/decisions"
        shared_input = (
            f"SOURCES:\n{evidence_text[:12000]}\n\n"
            f"USER QUESTION:\n{question}\n\n"
            f"CANDIDATE ANSWER:\n{candidate_answer}"
        )
        questions = {
            "is_grounded": {
                "type": "noul",
                "instructions": (
                    "Are the factual claims and numbers in the Candidate Answer supported by the Sources? "
                    "Ignore UI formatting requests such as 'in chart form' or 'as a table' because charts "
                    "are rendered separately by the frontend."
                ),
                "criteria": {
                    "true_description": (
                        "The facts, rules, and numbers in the Candidate Answer accurately match the Sources."
                    ),
                    "false_description": (
                        "The Candidate Answer invents facts or numbers not present in the Sources, contradicts "
                        "the Sources, or states that the Sources do not contain the requested topic."
                    ),
                },
            }
        }
        for dec_model in ("gemini-decision-2", "gemini-decision-1"):
            try:
                with httpx.Client(timeout=20.0) as client:
                    resp = client.post(
                        url,
                        headers={"x-goog-api-key": self._api_key},
                        json={
                            "model": dec_model,
                            "input": shared_input,
                            "questions": questions,
                        },
                    )
                    if resp.status_code == 404:
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                ans = (data.get("answers") or {}).get("is_grounded") or {}
                if "noul" in ans:
                    prob = round(float(ans["noul"]), 4)
                    conf = round(float(ans.get("confidence", max(prob, 1.0 - prob))), 4)
                    _LOGGER.info(
                        "Gemini Decisions API (%s): P(grounded)=%.2f confidence=%.2f",
                        dec_model,
                        prob,
                        conf,
                    )
                    return {
                        "model": dec_model,
                        "grounded_prob": prob,
                        "confidence": conf,
                    }
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                _LOGGER.warning(
                    "Gemini Decisions API (%s) unavailable; continuing with deterministic CRAG: %s",
                    dec_model,
                    sanitize_error(exc),
                )
                return None
        return None


class OllamaLLM:
    """Local offline Ollama `/api/chat` adapter."""

    is_live: bool = True
    provider_name: str = "ollama"
    api_surface: str = "ollama_chat"

    def __init__(self, *, base_url: str, model: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self.model_name = model
        self.last_usage: dict[str, int] = {}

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
