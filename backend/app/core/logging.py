"""Structured application logging with per-request correlation IDs.

Ensures every backend log line (RAG retrieval, LLM model discovery, fallback alerts,
SQL execution) carries the active `request_id` and never leaks secret API keys.
"""

from __future__ import annotations

import logging
import re
from contextvars import ContextVar

import httpx

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

_KEY_PARAM_RE = re.compile(r"([?&]key=)[^&\s'\"]+", re.IGNORECASE)


class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get("-")
        return True


def configure_logging(level: int = logging.INFO) -> None:
    """Configure clean structured logging for the `app` logger hierarchy."""
    app_logger = logging.getLogger("app")
    app_logger.setLevel(level)

    if not any(isinstance(h, logging.StreamHandler) for h in app_logger.handlers):
        handler = logging.StreamHandler()
        handler.setLevel(level)
        handler.addFilter(_RequestIdFilter())
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-7s | %(name)s | [req:%(request_id)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        app_logger.addHandler(handler)
        app_logger.propagate = False


def sanitize_error(exc: Exception) -> str:
    """Return a concise, secret-safe error summary suitable for logs and UI traces."""
    if isinstance(exc, httpx.HTTPStatusError):
        status_code = exc.response.status_code
        detail = ""
        try:
            payload = exc.response.json()
            if isinstance(payload, dict):
                err = payload.get("error")
                if isinstance(err, dict):
                    detail = str(err.get("message") or err.get("status") or "").strip()
                elif payload.get("detail"):
                    detail = str(payload["detail"]).strip()
        except (ValueError, TypeError):
            detail = (exc.response.text or "").strip()[:180]
        raw = f"HTTP {status_code}: {detail}" if detail else f"HTTP {status_code}"
    else:
        raw = f"{type(exc).__name__}: {exc}"

    return _KEY_PARAM_RE.sub(r"\1***", raw)[:260]
