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
    """Return real-time workspace accuracy, abstention, and route telemetry."""
    company_id = actor.company_id

    all_msgs = list(
        db.scalars(
            select(ChatMessage)
            .where(ChatMessage.company_id == company_id)
            .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        ).all()
    )

    last_user_q: dict[str, str] = {}
    assistant_pairs: list[tuple[str, ChatMessage]] = []
    for msg in all_msgs:
        if msg.role == "user":
            last_user_q[msg.session_id] = msg.content
        elif msg.role == "assistant":
            assistant_pairs.append((last_user_q.get(msg.session_id, ""), msg))

    total_turns = len(assistant_pairs)
    abstained_turns = sum(1 for _q, m in assistant_pairs if m.abstained)
    verified_turns = total_turns - abstained_turns
    verified_rate_pct = round((verified_turns / total_turns) * 100.0, 1) if total_turns else 100.0
    abstention_rate_pct = round((abstained_turns / total_turns) * 100.0, 1) if total_turns else 0.0

    sql_queries_run = sum(1 for _q, m in assistant_pairs if bool(m.sql))
    charts_generated = sum(1 for _q, m in assistant_pairs if m.chart_spec is not None)

    route_breakdown: dict[str, int] = {
        "documents": 0,
        "database": 0,
        "both": 0,
        "conversation": 0,
    }
    for _q, m in assistant_pairs:
        r_key = m.route or "conversation"
        route_breakdown[r_key] = route_breakdown.get(r_key, 0) + 1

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
    active_memories = int(
        db.scalar(
            select(func.count(UserMemory.id)).where(
                UserMemory.company_id == company_id,
                UserMemory.valid_to.is_(None),
            )
        )
        or 0
    )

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
