"""Embedding provider adapter (Cloud OpenAI / Gemini + Local Hash Fallback).

Turns text chunks and user queries into normalized dense float vectors so
ChromaDB can rank passages by semantic similarity. For Gemini, uses dynamic
model discovery so deprecated embedding models auto-upgrade cleanly.
"""

from __future__ import annotations

import hashlib
import math
import re
import time
from typing import Protocol

import httpx

from app.core.config import Settings, get_settings
from app.services.llm import discover_gemini_models, select_best_gemini_model

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_GEMINI_EMBED_PRIORITY: tuple[str, ...] = (
    "gemini-embedding-001",
    "text-embedding-004",
    "embedding-001",
)


class EmbeddingProviderProtocol(Protocol):
    @property
    def model_name(self) -> str: ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, query: str) -> list[float]: ...


class LocalHashEmbedder:
    """Zero-network deterministic hashed bag-of-words + bigram embedder.

    Used automatically in unit tests and when no external API key is configured,
    keeping cosine similarity semantically meaningful for overlapping terms and
    contextual headers without downloading multi-GB model weights.
    """

    def __init__(self, dimensions: int = 256) -> None:
        self._dim = dimensions

    @property
    def model_name(self) -> str:
        return f"local_hash:{self._dim}"

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self._dim
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            return vec

        features = list(tokens)
        # Add word bigrams to reward phrase matches (e.g., "penalty rate", "refund window")
        features.extend(f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1))

        for feat in features:
            digest = hashlib.sha256(feat.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % self._dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[bucket] += sign

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self._embed_one(query)


class OpenAIEmbedder:
    """Cloud OpenAI Embeddings adapter (`/v1/embeddings`)."""

    def __init__(self, *, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model

    @property
    def model_name(self) -> str:
        return f"openai:{self._model}"

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self._model, "input": texts},
            )
            resp.raise_for_status()
            data = resp.json()["data"]
        data.sort(key=lambda item: item["index"])
        return [item["embedding"] for item in data]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]


class GeminiEmbedder:
    """Cloud Gemini Embeddings adapter (`:embedContent`) with auto-discovery."""

    def __init__(self, *, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model.strip().removeprefix("models/")

    @property
    def model_name(self) -> str:
        return f"gemini:{self._resolve_model()}"

    def _resolve_model(self) -> str:
        available = discover_gemini_models(self._api_key, method="embedContent")
        if available:
            self._model = select_best_gemini_model(
                self._model,
                available,
                priority_order=_GEMINI_EMBED_PRIORITY,
                exclude_tokens=(),
            )
        return self._model

    def _embed_one(self, client: httpx.Client, model_id: str, text: str) -> list[float]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_id}:embedContent"
        )
        max_retries = 3
        for attempt in range(max_retries + 1):
            try:
                resp = client.post(
                    url,
                    headers={"x-goog-api-key": self._api_key},
                    json={"content": {"parts": [{"text": text}]}},
                )
                if resp.status_code in {429, 500, 502, 503, 504} and attempt < max_retries:
                    time.sleep(0.5 * (2**attempt))
                    continue
                resp.raise_for_status()
                return list(resp.json()["embedding"]["values"])
            except (httpx.TimeoutException, httpx.ConnectError):
                if attempt < max_retries:
                    time.sleep(0.5 * (2**attempt))
                    continue
                raise
        raise RuntimeError("Gemini embedding retries exhausted.")

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model_id = self._resolve_model()
        with httpx.Client(timeout=45.0) as client:
            return [self._embed_one(client, model_id, t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        model_id = self._resolve_model()
        with httpx.Client(timeout=45.0) as client:
            return self._embed_one(client, model_id, query)


def get_embedder(settings: Settings | None = None) -> EmbeddingProviderProtocol:
    """Resolve the active embedding adapter from Cloud/Hybrid settings."""
    cfg = settings or get_settings()

    if cfg.app_env == "test" or cfg.embedding_provider == "local_hash":
        return LocalHashEmbedder()

    if cfg.embedding_provider == "openai":
        key = cfg.openai_api_key.get_secret_value().strip()
        if key:
            return OpenAIEmbedder(api_key=key, model=cfg.openai_embedding_model)

    if cfg.embedding_provider == "gemini":
        key = cfg.gemini_api_key.get_secret_value().strip()
        if key:
            return GeminiEmbedder(api_key=key, model=cfg.gemini_embedding_model)

    return LocalHashEmbedder()
