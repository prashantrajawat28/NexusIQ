"""OCR adapter supporting Cloud Gemini Vision (default) and optional local Tesseract."""

from __future__ import annotations

import base64
import io
import logging

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import sanitize_error
from app.services.llm import discover_gemini_models, select_best_gemini_model

_LOGGER = logging.getLogger(__name__)


def ocr_image_bytes(image_bytes: bytes, settings: Settings | None = None) -> str:
    """Extract text from a scanned page PNG using the configured OCR_PROVIDER."""
    cfg = settings or get_settings()
    if cfg.ocr_provider == "none":
        return ""

    if cfg.ocr_provider == "gemini_vision":
        api_key = cfg.gemini_api_key.get_secret_value().strip()
        if api_key:
            return _ocr_with_gemini_vision(
                image_bytes=image_bytes,
                api_key=api_key,
                model=cfg.gemini_chat_model,
            )

    # Fallback to local Tesseract if installed on the host.
    return _ocr_with_tesseract(image_bytes)


def _ocr_with_gemini_vision(*, image_bytes: bytes, api_key: str, model: str) -> str:
    available = discover_gemini_models(api_key, method="generateContent")
    resolved_model = select_best_gemini_model(model, available)
    b64 = base64.b64encode(image_bytes).decode("ascii")
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{resolved_model}:generateContent"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            "Extract all visible text and tables from this document page "
                            "accurately in reading order. Return plain text only."
                        )
                    },
                    {"inline_data": {"mime_type": "image/png", "data": b64}},
                ]
            }
        ]
    }
    try:
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(
                url,
                headers={"x-goog-api-key": api_key},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            return ""
        parts = candidates[0].get("content", {}).get("parts") or []
        return "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        _LOGGER.warning(
            "Gemini Vision OCR failed for model '%s': %s",
            resolved_model,
            sanitize_error(exc),
        )
        return ""


def _ocr_with_tesseract(image_bytes: bytes) -> str:
    try:
        import pytesseract  # type: ignore[import-not-found]
        from PIL import Image  # type: ignore[import-not-found]

        with Image.open(io.BytesIO(image_bytes)) as img:
            return str(pytesseract.image_to_string(img)).strip()
    except (ImportError, OSError, RuntimeError):
        return ""
