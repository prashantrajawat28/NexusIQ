"""Temporally Versioned Episodic Memory Management Routes (`GET/POST/DELETE /memories`).

Strictly enforces `(company_id, user_id)` isolation and pre-persist PII scrubbing
so users can inspect, save, and revoke their own active KPI definitions and preferences.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.schemas import UserMemoryCreateRequest, UserMemoryPublic
from app.core.permissions import require_chat
from app.db.session import get_db
from app.db.tables import User, UserMemory
from app.services.memory_store import (
    get_active_memories,
    revoke_memory,
    upsert_temporal_memory,
)

router = APIRouter(prefix="/memories", tags=["memories"])


@router.get("", response_model=list[UserMemoryPublic])
def list_memories(
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> list[UserMemory]:
    """List active (`valid_to IS NULL`) memories scoped to the authenticated `(company_id, user_id)`."""
    return get_active_memories(db, company_id=actor.company_id, user_id=actor.id, limit=50)


@router.post("", response_model=UserMemoryPublic, status_code=status.HTTP_201_CREATED)
def create_or_update_memory(
    payload: UserMemoryCreateRequest,
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> UserMemory:
    """Save or supersede an explicit business definition / preference (PII-scrubbed before persist)."""
    return upsert_temporal_memory(
        db,
        company_id=actor.company_id,
        user_id=actor.id,
        fact_type=payload.fact_type,
        fact_text=payload.fact_text,
        source_session_id=payload.source_session_id,
        allow_memory_write=True,
    )


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(
    memory_id: int,
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> None:
    """Revoke an active memory belonging strictly to the authenticated `(company_id, user_id)`."""
    revoked = revoke_memory(
        db,
        company_id=actor.company_id,
        user_id=actor.id,
        memory_id=memory_id,
    )
    if not revoked:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active memory not found.")
