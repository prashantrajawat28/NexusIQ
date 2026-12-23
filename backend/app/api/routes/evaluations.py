"""Live Accuracy Checks & Workspace Evaluation Telemetry (`GET /evaluations/summary`).

Computes real tenant-scoped KPIs directly from PostgreSQL `chat_messages`,
`documents`, `data_sources`, and `user_memories` so the Accuracy Checks UI
reflects live production performance instead of static placeholders.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import require_chat
from app.db.session import get_db
from app.db.tables import ChatMessage, DataSource, Document, User, UserMemory

router = APIRouter(prefix="/evaluations", tags=["evaluations"])


class RecentEvaluationTurn(BaseModel):
    id: int
    session_id: str
    question: str
    answer_preview: str
    route: str
    citations_count: int
    has_sql: bool
    has_chart: bool
    abstained: bool
    created_at: datetime


class EvaluationSummaryResponse(BaseModel):
    total_turns: int
    verified_turns: int
    abstained_turns: int
    verified_rate_pct: float
    abstention_rate_pct: float
    sql_queries_run: int
    charts_generated: int
    documents_ready: int
    datasets_connected: int
    active_memories: int
    route_breakdown: dict[str, int]
    recent_turns: list[RecentEvaluationTurn]


@router.get("/summary", response_model=EvaluationSummaryResponse)
def get_evaluation_summary(
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> EvaluationSummaryResponse:
    """Return workspace telemetry scoped to actor (company-wide for admins; self-only for non-admins)."""
    company_id = actor.company_id
    is_admin = actor.role in {"admin", "super_admin"}

    msg_filters = [ChatMessage.company_id == company_id]
    if not is_admin:
        msg_filters.append(ChatMessage.user_id == actor.id)

    assistant_filters = [*msg_filters, ChatMessage.role == "assistant"]
    total_turns = int(db.scalar(select(func.count(ChatMessage.id)).where(*assistant_filters)) or 0)
    abstained_turns = int(
        db.scalar(
            select(func.count(ChatMessage.id)).where(
                *assistant_filters, ChatMessage.abstained.is_(True)
            )
        )
        or 0
    )
    verified_turns = total_turns - abstained_turns
    verified_rate_pct = round((verified_turns / total_turns) * 100.0, 1) if total_turns else 100.0
    abstention_rate_pct = round((abstained_turns / total_turns) * 100.0, 1) if total_turns else 0.0

    sql_queries_run = int(
        db.scalar(
            select(func.count(ChatMessage.id)).where(
                *assistant_filters, ChatMessage.sql.is_not(None), ChatMessage.sql != ""
            )
        )
        or 0
    )
    charts_generated = int(
        db.scalar(
            select(func.count(ChatMessage.id)).where(
                *assistant_filters, ChatMessage.chart_spec.is_not(None)
            )
        )
        or 0
    )

    route_breakdown: dict[str, int] = {
        "documents": 0,
        "database": 0,
        "both": 0,
        "conversation": 0,
    }
    for route_name, cnt in db.execute(
        select(ChatMessage.route, func.count(ChatMessage.id))
        .where(*assistant_filters)
        .group_by(ChatMessage.route)
    ).all():
        r_key = route_name or "conversation"
        route_breakdown[r_key] = route_breakdown.get(r_key, 0) + int(cnt or 0)

    # Fetch only the most recent 100 scoped messages to pair the latest 25 Q&A turns safely
    recent_msgs = list(
        reversed(
            list(
                db.scalars(
                    select(ChatMessage)
                    .where(*msg_filters)
                    .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
                    .limit(100)
                ).all()
            )
        )
    )
    last_user_q: dict[str, str] = {}
    assistant_pairs: list[tuple[str, ChatMessage]] = []
    for msg in recent_msgs:
        if msg.role == "user":
            last_user_q[msg.session_id] = msg.content
        elif msg.role == "assistant":
            assistant_pairs.append((last_user_q.get(msg.session_id, ""), msg))

    documents_ready = int(
        db.scalar(
            select(func.count(Document.id)).where(
                Document.company_id == company_id,
                Document.status == "ready",
            )
        )
        or 0
    )
    datasets_connected = int(
        db.scalar(
            select(func.count(DataSource.id)).where(
                DataSource.company_id == company_id,
                DataSource.status == "active",
            )
        )
        or 0
    )
    mem_filters = [UserMemory.company_id == company_id, UserMemory.valid_to.is_(None)]
    if not is_admin:
        mem_filters.append(UserMemory.user_id == actor.id)
    active_memories = int(db.scalar(select(func.count(UserMemory.id)).where(*mem_filters)) or 0)

    recent_turns = [
        RecentEvaluationTurn(
            id=m.id,
            session_id=m.session_id,
            question=q[:160] or "(session turn)",
            answer_preview=(m.content or "")[:200],
            route=m.route or "conversation",
            citations_count=len(m.citations or []),
            has_sql=bool(m.sql),
            has_chart=m.chart_spec is not None,
            abstained=bool(m.abstained),
            created_at=m.created_at,
        )
        for q, m in reversed(assistant_pairs[-25:])
    ]

    return EvaluationSummaryResponse(
        total_turns=total_turns,
        verified_turns=verified_turns,
        abstained_turns=abstained_turns,
        verified_rate_pct=verified_rate_pct,
        abstention_rate_pct=abstention_rate_pct,
        sql_queries_run=sql_queries_run,
        charts_generated=charts_generated,
        documents_ready=documents_ready,
        datasets_connected=datasets_connected,
        active_memories=active_memories,
        route_breakdown=route_breakdown,
        recent_turns=recent_turns,
    )
