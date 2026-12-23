"""External Widget & Headless Integration Routes (`/external/*`).

Authenticated via `X-API-Key` (SHA-256 lookup in `app_meta.api_keys`).
Strictly enforces VMG guardrail `allow_memory_write=False` and `user_id=None`
so anonymous public visitors can never poison tenant or user episodic memory
and can only query public (non-private) tenant documents.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import (
    ChatResponse,
    ExternalChatRequest,
    ExternalConfigResponse,
    WidgetConfigUpdateRequest,
)
from app.core.config import get_settings
from app.core.logging import company_id_var, sanitize_error
from app.core.permissions import require_manage_api_keys
from app.core.rate_limit import enforce_rate_limit
from app.core.security import hash_token
from app.db.base import utc_now
from app.db.session import get_db
from app.db.tables import ApiKey, ChatMessage, Company, User
from app.graph.multi_agent_graph import run_multi_agent_turn
from app.services.audit import extract_client_ip, record_audit_event
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/external", tags=["external"])
_LOGGER = logging.getLogger(__name__)


def _authenticate_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> tuple[Company, ApiKey]:
    if not x_api_key or not x_api_key.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header.",
        )

    digest = hash_token(x_api_key.strip())
    key_row = db.scalar(
        select(ApiKey).where(ApiKey.key_hash == digest, ApiKey.is_active.is_(True))
    )
    if key_row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key.",
        )

    company = db.scalar(select(Company).where(Company.company_id == key_row.company_id))
    if company is None or company.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant company is suspended.",
        )

    key_row.last_used_at = utc_now()
    db.commit()
    company_id_var.set(company.company_id)
    return company, key_row


def _allowed_routes_for_company(company: Company) -> list[str]:
    """Default external widgets strictly to public documents + conversation (never internal SQL)."""
    cfg = company.config or {}
    agent_scope = cfg.get("agent_scope") if isinstance(cfg, dict) else None
    if isinstance(agent_scope, dict) and isinstance(agent_scope.get("allowed_routes"), list):
        routes = [str(r) for r in agent_scope["allowed_routes"] if str(r)]
        if routes:
            return routes
    return ["conversation", "documents"]


def _format_sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


_WIDGET_JS_PATH = Path(__file__).resolve().parents[4] / "frontend" / "public" / "widget.v2.js"


@router.get("/widget.js")
def serve_widget_js() -> FileResponse:
    """Serve the Shadow DOM `<nexusiq-widget>` bundle directly from the API edge."""
    if not _WIDGET_JS_PATH.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Widget bundle not found.")
    return FileResponse(
        path=_WIDGET_JS_PATH,
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache", "X-Widget-Version": "2.2.1"},
    )


@router.get("/config", response_model=ExternalConfigResponse)
def get_external_config(
    auth: tuple[Company, ApiKey] = Depends(_authenticate_api_key),
) -> ExternalConfigResponse:
    """Return remote white-label widget configuration for the authenticated tenant."""
    company, _key = auth
    cfg = company.config or {}
    return ExternalConfigResponse(
        company_id=company.company_id,
        company_name=company.name,
        branding=dict(cfg.get("branding") or {}) if isinstance(cfg, dict) else {},
        behavior=dict(cfg.get("behavior") or {}) if isinstance(cfg, dict) else {},
        agent_scope=dict(cfg.get("agent_scope") or {}) if isinstance(cfg, dict) else {},
    )


@router.get("/widget-config", response_model=ExternalConfigResponse)
def get_admin_widget_config(
    current_user: User = Depends(require_manage_api_keys),
    db: Session = Depends(get_db),
) -> ExternalConfigResponse:
    """Return the tenant's saved Widget Studio configuration for the Admin Control Plane."""
    company = db.scalar(select(Company).where(Company.company_id == current_user.company_id))
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found.")
    cfg = company.config or {}
    return ExternalConfigResponse(
        company_id=company.company_id,
        company_name=company.name,
        branding=dict(cfg.get("branding") or {}) if isinstance(cfg, dict) else {},
        behavior=dict(cfg.get("behavior") or {}) if isinstance(cfg, dict) else {},
        agent_scope=dict(cfg.get("agent_scope") or {}) if isinstance(cfg, dict) else {},
    )


@router.put("/widget-config", response_model=ExternalConfigResponse)
def update_admin_widget_config(
    payload: WidgetConfigUpdateRequest,
    request: Request,
    current_user: User = Depends(require_manage_api_keys),
    db: Session = Depends(get_db),
) -> ExternalConfigResponse:
    """Save Widget Studio branding, behavior, and agent scopes to PostgreSQL (`companies.config`)."""
    stmt = select(Company).where(Company.company_id == current_user.company_id)
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    company = db.scalar(stmt)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found.")

    existing = dict(company.config or {}) if isinstance(company.config, dict) else {}
    existing["branding"] = payload.branding.model_dump()
    existing["behavior"] = payload.behavior.model_dump()
    if payload.agent_scope is not None:
        existing["agent_scope"] = payload.agent_scope.model_dump()
    company.config = existing

    record_audit_event(
        db,
        company_id=current_user.company_id,
        action="widget.config.updated",
        resource_type="company",
        resource_id=company.company_id,
        actor=current_user,
        details={
            "bot_name": existing["branding"].get("bot_name"),
            "theme": existing["branding"].get("theme"),
            "launcher_icon": existing["branding"].get("launcher_icon"),
            "position": existing["branding"].get("position"),
        },
        ip_address=extract_client_ip(request),
    )
    db.commit()
    db.refresh(company)

    return ExternalConfigResponse(
        company_id=company.company_id,
        company_name=company.name,
        branding=dict(existing.get("branding") or {}),
        behavior=dict(existing.get("behavior") or {}),
        agent_scope=dict(existing.get("agent_scope") or {}),
    )


@router.post("/chat", response_model=ChatResponse)
def external_chat_sync(
    payload: ExternalChatRequest,
    auth: tuple[Company, ApiKey] = Depends(_authenticate_api_key),
    db: Session = Depends(get_db),
) -> ChatResponse:
    """Synchronous external widget chat with rate limiting & hard `allow_memory_write=False`."""
    company, key_row = auth
    enforce_rate_limit(
        bucket=f"apikey:{key_row.id}",
        limit_per_minute=key_row.rate_limit_per_minute,
        detail="API key rate limit exceeded. Please try again in a moment.",
    )
    session_id = (payload.session_id or "").strip() or f"ext_{uuid.uuid4().hex[:16]}"
    result = run_multi_agent_turn(
        db=db,
        company_id=company.company_id,
        user_id=None,
        session_id=session_id,
        question=payload.message,
        source_channel="external_widget",
        allow_memory_write=False,
        allowed_routes=_allowed_routes_for_company(company),
        vector_store=get_vector_store(),
        settings=get_settings(),
    )
    db.add_all(
        [
            ChatMessage(
                company_id=company.company_id,
                session_id=session_id,
                user_id=None,
                role="user",
                content=payload.message,
                citations=[],
                abstained=False,
            ),
            ChatMessage(
                company_id=company.company_id,
                session_id=session_id,
                user_id=None,
                role="assistant",
                content=str(result.get("answer") or ""),
                route=result.get("initial_route"),
                both_mode=result.get("both_execution_mode"),
                sql=None,
                citations=list(result.get("citations") or []),
                chart_spec=None,
                abstained=bool(result.get("abstained", False)),
            ),
        ]
    )
    db.commit()

    # Never leak internal SQL queries, raw table rows, or internal reasoning traces to public callers
    return ChatResponse(
        session_id=session_id,
        answer=str(result.get("answer") or ""),
        route=str(result.get("initial_route") or "conversation"),
        both_mode=result.get("both_execution_mode"),
        agents_used=list(result.get("agents_used") or []),
        sql=None,
        database_rows=[],
        chart_spec=None,
        citations=list(result.get("citations") or []),
        abstained=bool(result.get("abstained", False)),
        crag_verdict={},
        hop_context={},
        reasoning_trace=[],
    )


@router.post("/chat/stream")
def external_chat_stream(
    payload: ExternalChatRequest,
    auth: tuple[Company, ApiKey] = Depends(_authenticate_api_key),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Real-time SSE external widget endpoint with rate limiting & error-safe streaming."""
    company, key_row = auth
    enforce_rate_limit(
        bucket=f"apikey:{key_row.id}",
        limit_per_minute=key_row.rate_limit_per_minute,
        detail="API key rate limit exceeded. Please try again in a moment.",
    )
    session_id = (payload.session_id or "").strip() or f"ext_{uuid.uuid4().hex[:16]}"
    vs = get_vector_store()
    cfg = get_settings()
    allowed_routes = _allowed_routes_for_company(company)

    def _event_generator() -> Iterator[str]:
        event_q: queue.Queue[tuple[str, dict[str, Any]] | None] = queue.Queue()
        _PUBLIC_ALLOWED_EVENTS = frozenset({"stage", "citations", "token", "done"})

        def _on_event(name: str, data: dict[str, Any]) -> None:
            if name in _PUBLIC_ALLOWED_EVENTS:
                event_q.put((name, data))

        def _runner() -> None:
            try:
                run_multi_agent_turn(
                    db=db,
                    company_id=company.company_id,
                    user_id=None,
                    session_id=session_id,
                    question=payload.message,
                    source_channel="external_widget",
                    allow_memory_write=False,
                    allowed_routes=allowed_routes,
                    on_event=_on_event,
                    vector_store=vs,
                    settings=cfg,
                )
            except Exception as exc:  # noqa: BLE001 - always emit clean SSE error instead of raw disconnect
                _LOGGER.warning("External widget stream failed: %s", sanitize_error(exc))
                event_q.put(("error", {"detail": "Unable to complete response right now. Please retry."}))
            finally:
                event_q.put(None)

        worker = threading.Thread(target=_runner, daemon=True)
        worker.start()
        while True:
            try:
                item = event_q.get(timeout=10.0)
            except queue.Empty:
                yield ": keepalive\n\n"
                continue
            if item is None:
                break
            ev_name, ev_data = item
            yield _format_sse(ev_name, ev_data)
        worker.join(timeout=1.0)

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
