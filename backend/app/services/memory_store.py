"""Temporally Versioned Episodic Memory & Verifiable Memory Governance (`memory_store.py`).

Implements V2+ P0 memory lifecycle:
  - Strict `(company_id, user_id)` isolation on every read/write/revoke.
  - Pre-persist PII scrubbing via `scrub_pii_for_storage()` so raw emails, SSNs,
    credit cards, phones, or IBANs never persist into `app_meta.user_memories`.
  - Atomic temporal superseding: updating an active `fact_type` closes the prior
    record (`valid_to = NOW()`, `superseded_by = new_id`) instead of creating
    contradictory active facts.
  - Hard write-block when `allow_memory_write=False` (external widget VMG rule).
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.db.tables import UserMemory
from app.services.pii_guard import scrub_pii_for_storage


class MemoryWriteBlockedError(PermissionError):
    """Raised when a channel with `allow_memory_write=False` attempts to persist memory."""


_RULE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "kpi_definition",
        re.compile(
            r"(?:define|definition\s+of)\s+['\"]?([a-zA-Z0-9_\s-]{2,40})['\"]?\s+(?:as|=)\s+(.+)",
            re.IGNORECASE,
        ),
    ),
    (
        "user_preference",
        re.compile(
            r"(?:from\s+now\s+on|always\s+remember|remember\s+that)[,:]?\s+(.+)",
            re.IGNORECASE,
        ),
    ),
]


def _normalize_fact_type(fact_type: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_:-]+", "_", fact_type.strip().lower()).strip("_")
    return cleaned[:64] or "general"


def get_active_memories(
    db: Session,
    *,
    company_id: str,
    user_id: int,
    limit: int = 25,
) -> list[UserMemory]:
    """Return only active (`valid_to IS NULL`) temporal memories for `(company_id, user_id)`."""
    stmt = (
        select(UserMemory)
        .where(
            UserMemory.company_id == company_id,
            UserMemory.user_id == user_id,
            UserMemory.valid_to.is_(None),
        )
        .order_by(UserMemory.valid_from.desc(), UserMemory.id.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def upsert_temporal_memory(
    db: Session,
    *,
    company_id: str,
    user_id: int,
    fact_type: str,
    fact_text: str,
    source_session_id: str | None = None,
    allow_memory_write: bool = True,
    commit: bool = True,
) -> UserMemory:
    """Insert a new active memory and atomically supersede any active fact of the same `fact_type`."""
    if not allow_memory_write:
        raise MemoryWriteBlockedError(
            "Memory writes are blocked for this channel (allow_memory_write=False)."
        )

    norm_type = _normalize_fact_type(fact_type)
    scrubbed_text = scrub_pii_for_storage(fact_text.strip())
    if not scrubbed_text:
        raise ValueError("Memory fact_text cannot be empty.")

    now = utc_now()
    existing_active = list(
        db.scalars(
            select(UserMemory).where(
                UserMemory.company_id == company_id,
                UserMemory.user_id == user_id,
                UserMemory.fact_type == norm_type,
                UserMemory.valid_to.is_(None),
            )
        ).all()
    )

    new_row = UserMemory(
        company_id=company_id,
        user_id=user_id,
        fact_type=norm_type,
        fact_text=scrubbed_text,
        valid_from=now,
        valid_to=None,
        superseded_by=None,
        source_session_id=source_session_id,
        created_at=now,
    )
    db.add(new_row)
    db.flush()

    for old in existing_active:
        old.valid_to = now
        old.superseded_by = new_row.id

    if commit:
        db.commit()
        db.refresh(new_row)
    return new_row


def revoke_memory(
    db: Session,
    *,
    company_id: str,
    user_id: int,
    memory_id: int,
    commit: bool = True,
) -> bool:
    """Close an active memory belonging strictly to `(company_id, user_id)`."""
    row = db.scalar(
        select(UserMemory).where(
            UserMemory.id == memory_id,
            UserMemory.company_id == company_id,
            UserMemory.user_id == user_id,
            UserMemory.valid_to.is_(None),
        )
    )
    if row is None:
        return False

    row.valid_to = utc_now()
    if commit:
        db.commit()
    return True


def consolidate_memories(
    db: Session,
    *,
    company_id: str,
    user_id: int,
    commit: bool = True,
) -> int:
    """Merge duplicate active memories (same `fact_type` + normalized text), closing older copies."""
    active = list(
        db.scalars(
            select(UserMemory)
            .where(
                UserMemory.company_id == company_id,
                UserMemory.user_id == user_id,
                UserMemory.valid_to.is_(None),
            )
            .order_by(UserMemory.valid_from.desc(), UserMemory.id.desc())
        ).all()
    )
    seen: dict[tuple[str, str], int] = {}
    now = utc_now()
    closed = 0
    for row in active:
        key = (row.fact_type, row.fact_text.strip().lower())
        if key in seen:
            row.valid_to = now
            row.superseded_by = seen[key]
            closed += 1
        else:
            seen[key] = row.id

    if commit and closed > 0:
        db.commit()
    return closed


def extract_memory_candidate(text: str) -> tuple[str, str] | None:
    """Detect explicit reusable business definitions or preferences from a user turn."""
    cleaned = text.strip()
    if not cleaned:
        return None

    for kind, pattern in _RULE_PATTERNS:
        m = pattern.search(cleaned)
        if not m:
            continue
        if kind == "kpi_definition":
            term = re.sub(r"\s+", "_", m.group(1).strip().lower())
            return f"kpi:{term}", cleaned
        return kind, m.group(1).strip()

    return None
