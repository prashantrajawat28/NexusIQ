"""FastAPI entrypoint for NexusIQ Control Plane (Sprint 1).

Enforces explicit CORS allowlists, mandatory HTTP security headers,
request correlation IDs (`X-Request-ID`), and mounts Sprint 1 routes.
"""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    api_keys,
    audit,
    auth,
    chat,
    companies,
    documents,
    evaluations,
    external_chat,
    health,
    memories,
    sources,
    users,
)
from app.core.config import Settings, get_settings
from app.core.logging import company_id_var, configure_logging, request_id_var

_LOGGER = logging.getLogger(__name__)


def _rehydrate_vectors_in_background(cfg: Settings) -> None:
    """Sync ChromaDB vectors against Supabase PostgreSQL (restores missing & prunes stale IDs)."""
    try:
        from app.db.session import get_session_factory
        from app.services.embeddings import get_embedder
        from app.services.vector_store import get_vector_store

        store = get_vector_store()
        factory = get_session_factory()
        with factory() as db:
            stats = store.rehydrate_from_db(db=db, embedder=get_embedder(cfg))
            if stats["restored"] or stats["pruned"]:
                _LOGGER.info(
                    "Vector store sync complete: restored=%d reembedded=%d pruned=%d",
                    stats["restored"],
                    stats["reembedded"],
                    stats["pruned"],
                )
    except (OSError, RuntimeError, ValueError) as exc:  # pragma: no cover - defensive startup hook
        _LOGGER.warning("Vector store startup rehydration skipped: %s", exc)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory so tests and production boot with isolated configs."""
    cfg = settings or get_settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if cfg.app_env == "production":
            threading.Thread(
                target=_rehydrate_vectors_in_background,
                args=(cfg,),
                daemon=True,
                name="nexusiq-vector-rehydrate",
            ).start()
        yield

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        docs_url="/docs" if cfg.app_env != "production" else None,
        redoc_url="/redoc" if cfg.app_env != "production" else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def security_headers_and_request_id(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = request_id
        token = request_id_var.set(request_id)
        co_token = company_id_var.set("-")
        try:
            response = await call_next(request)
        finally:
            company_id_var.reset(co_token)
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if request.url.path.startswith("/auth"):
            response.headers["Cache-Control"] = "no-store"
        return response

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(companies.router)
    app.include_router(audit.router)
    app.include_router(api_keys.router)
    app.include_router(documents.router)
    app.include_router(sources.router)
    app.include_router(chat.router)
    app.include_router(evaluations.router)
    app.include_router(memories.router)
    app.include_router(external_chat.router)

    return app


app = create_app()
