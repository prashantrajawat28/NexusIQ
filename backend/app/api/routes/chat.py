"""Multi-Agent Chat, Real-Time SSE Streaming, Session History & HITL Approval Routes."""

from __future__ import annotations

import json
import logging
import queue
import threading
import uuid
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.schemas import (
    ChatMessagePublic,
    ChatRequest,
    ChatResponse,
    ChatSessionSummary,
    HitlApprovalPublic,
    HitlApproveRequest,
)
from app.core.config import get_settings
from app.core.logging import sanitize_error
from app.core.permissions import require_chat
from app.core.rate_limit import enforce_rate_limit
from app.db.session import get_db
from app.db.tables import ChatMessage, HitlApproval, User
from app.graph.multi_agent_graph import run_multi_agent_turn
from app.services.audit import extract_client_ip, record_audit_event
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/chat", tags=["chat"])
_LOGGER = logging.getLogger(__name__)


def _format_sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _persist_turn(
    db: Session,
    *,
    company_id: str,
    user_id: int | None,
    session_id: str,
    question: str,
    result: dict[str, Any],
) -> None:
    user_msg = ChatMessage(
        company_id=company_id,
        session_id=session_id,
        user_id=user_id,
        role="user",
        content=question,
        citations=[],
        abstained=False,
    )
    assistant_msg = ChatMessage(
        company_id=company_id,
        session_id=session_id,
        user_id=user_id,
        role="assistant",
        content=str(result.get("answer") or ""),
        route=result.get("initial_route"),
        both_mode=result.get("both_execution_mode"),
        sql=result.get("sql"),
        citations=list(result.get("citations") or []),
        chart_spec=result.get("chart_spec"),
        abstained=bool(result.get("abstained", False)),
    )
    db.add_all([user_msg, assistant_msg])
    db.commit()


@router.post("", response_model=ChatResponse)
def chat_sync(
    payload: ChatRequest,
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> ChatResponse:
    """Execute one LangGraph multi-agent turn synchronously and persist chat history."""
    cfg = get_settings()
    if cfg.app_env != "test":
        enforce_rate_limit(bucket=f"chat:user:{actor.id}", limit_per_minute=60)
    session_id = (payload.session_id or "").strip() or f"sess_{uuid.uuid4().hex[:16]}"
    result = run_multi_agent_turn(
        db=db,
        company_id=actor.company_id,
        user_id=actor.id,
        session_id=session_id,
        question=payload.message,
        source_channel="web",
        allow_memory_write=True,
        vector_store=get_vector_store(),
        settings=cfg,
    )
    _persist_turn(
        db,
        company_id=actor.company_id,
        user_id=actor.id,
        session_id=session_id,
        question=payload.message,
        result=dict(result),
    )
    return ChatResponse(
        session_id=session_id,
        answer=str(result.get("answer") or ""),
        route=str(result.get("initial_route") or "conversation"),
        both_mode=result.get("both_execution_mode"),
        agents_used=list(result.get("agents_used") or []),
        sql=result.get("sql"),
        database_rows=list(result.get("database_rows") or []),
        chart_spec=result.get("chart_spec"),
        citations=list(result.get("citations") or []),
        abstained=bool(result.get("abstained", False)),
        crag_verdict=dict(result.get("crag_verdict") or {}),
        hop_context=dict(result.get("hop_context") or {}),
        reasoning_trace=list(result.get("reasoning_trace") or []),
    )


@router.post("/stream")
def chat_stream(
    payload: ChatRequest,
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Stream real-time SSE events (`stage`, `reasoning`, `sql`, `chart_spec`, `citations`, `token`, `done`)."""
    cfg = get_settings()
    if cfg.app_env != "test":
        enforce_rate_limit(bucket=f"chat:user:{actor.id}", limit_per_minute=60)
    session_id = (payload.session_id or "").strip() or f"sess_{uuid.uuid4().hex[:16]}"
    vs = get_vector_store()

    def _event_generator() -> Iterator[str]:
        event_q: queue.Queue[tuple[str, dict[str, Any]] | None] = queue.Queue()

        def _on_event(name: str, data: dict[str, Any]) -> None:
            event_q.put((name, data))

        def _runner() -> None:
            try:
                result = run_multi_agent_turn(
                    db=db,
                    company_id=actor.company_id,
                    user_id=actor.id,
                    session_id=session_id,
                    question=payload.message,
                    source_channel="web",
                    allow_memory_write=True,
                    on_event=_on_event,
                    vector_store=vs,
                    settings=cfg,
                )
                _persist_turn(
                    db,
                    company_id=actor.company_id,
                    user_id=actor.id,
                    session_id=session_id,
                    question=payload.message,
                    result=dict(result),
                )
            except Exception as exc:  # noqa: BLE001 - emit structured SSE error instead of raw disconnect
                _LOGGER.warning("Chat stream failed: %s", sanitize_error(exc))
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


@router.get("/sessions", response_model=list[ChatSessionSummary])
def list_chat_sessions(
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> list[ChatSessionSummary]:
    """List recent chat sessions scoped strictly to `(company_id, user_id)`."""
    rows = list(
        db.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.company_id == actor.company_id,
                ChatMessage.user_id == actor.id,
            )
            .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        ).all()
    )
    sessions: dict[str, dict[str, Any]] = {}
    for msg in rows:
        entry = sessions.get(msg.session_id)
        if entry is None:
            title = msg.content[:80] if msg.role == "user" else "New Chat"
            sessions[msg.session_id] = {
                "session_id": msg.session_id,
                "title": title,
                "message_count": 1,
                "last_message_at": msg.created_at,
            }
        else:
            entry["message_count"] += 1
            entry["last_message_at"] = max(msg.created_at, entry["last_message_at"])

    ordered = sorted(sessions.values(), key=lambda item: item["last_message_at"], reverse=True)
    return [ChatSessionSummary(**item) for item in ordered]


@router.get("/sessions/{session_id}", response_model=list[ChatMessagePublic])
def get_chat_session(
    session_id: str,
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> list[ChatMessage]:
    """Return ordered messages for a single chat session scoped to `(company_id, user_id)`."""
    rows = list(
        db.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.company_id == actor.company_id,
                ChatMessage.user_id == actor.id,
                ChatMessage.session_id == session_id,
            )
            .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        ).all()
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
    return rows


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat_session(
    session_id: str,
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> None:
    """Delete all messages in a chat session scoped to `(company_id, user_id)`."""
    result = db.execute(
        delete(ChatMessage).where(
            ChatMessage.company_id == actor.company_id,
            ChatMessage.user_id == actor.id,
            ChatMessage.session_id == session_id,
        )
    )
    db.commit()
    if (result.rowcount or 0) == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")


@router.post("/approve", response_model=HitlApprovalPublic)
def approve_hitl_action(
    payload: HitlApproveRequest,
    request: Request,
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> HitlApproval:
    """Approve or reject a pending HITL write/mutation tool checkpoint."""
    if actor.role == "viewer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Viewers cannot approve or modify HITL write actions.",
        )

    stmt = select(HitlApproval).where(
        HitlApproval.action_id == payload.action_id,
        HitlApproval.company_id == actor.company_id,
    )
    if actor.role not in {"admin", "super_admin"}:
        stmt = stmt.where(HitlApproval.user_id == actor.id)
    row = db.scalar(stmt)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="HITL action not found.")
    if row.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"HITL action is already '{row.status}'.",
        )

    row.status = payload.decision
    if payload.edited_payload is not None:
        row.payload = payload.edited_payload

    record_audit_event(
        db,
        company_id=actor.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action=f"hitl.{payload.decision}",
        resource_type="hitl_approval",
        resource_id=row.action_id,
        details={"tool_name": row.tool_name, "thread_id": row.thread_id},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(row)
    return row
