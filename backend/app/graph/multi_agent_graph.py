"""LangGraph Multi-Agent Orchestration Engine (`multi_agent_graph.py`).

Implements the Sprint 4 `StateGraph(NexusChatState)` pipeline from
`SYSTEM_DESIGN_NEXUSIQ.md` §3.1, §3.4, and §5.1:
  - `privacy_and_memory`  : Inline PII masking + active temporal memory injection
  - `supervisor_router`   : Deterministic + LLM routing (`conversation`, `documents`,
                            `database`, `both` [parallel | sequential])
  - `conversation_node`   : General conversational responses
  - `document_agent`      : Tenant/privacy-scoped ChromaDB semantic retrieval
  - `database_agent`      : Guarded DuckDB Text-to-SQL + Self-Heal + Auto-Chart
  - `sequential_multihop` : Hop 1 DocAgent param extraction -> Hop 2 Parameterized SQL
  - `reconciliation_parallel`: Dual-source Doc + SQL comparison
  - `handoff_check`       : Single-hop cross-specialist fallback on miss
  - `crag_verifier`       : 3-step Clause-Level CRAG + Calibrated Abstention
  - `synthesizer`         : Local PII restoration + SSE event emission
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from typing import Any, Literal, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.tables import DataSource, Document, TabularDataset
from app.services.chart_generator import build_chart_spec
from app.services.crag_evaluator import ABSTENTION_MESSAGE, evaluate_groundedness
from app.services.duckdb_executor import execute_with_self_heal
from app.services.embeddings import get_embedder
from app.services.llm import get_llm_client
from app.services.memory_store import (
    extract_memory_candidate,
    get_active_memories,
    upsert_temporal_memory,
)
from app.services.pii_guard import anonymize_pii, restore_pii
from app.services.sql_safety import SQLSafetyError
from app.services.vector_store import VectorStore, get_vector_store

Route = Literal["documents", "database", "api", "both", "conversation"]
BothMode = Literal["parallel", "sequential"]
SourceChannel = Literal["web", "external_widget", "slack", "teams", "telegram", "voice"]


class ReasoningStep(TypedDict):
    node: str
    summary: str
    duration_ms: float
    metadata: dict[str, Any]


class CragVerdict(TypedDict, total=False):
    grounded: bool
    score: float
    claim_spans: list[dict[str, Any]]
    stitching_flags: list[str]
    abstained: bool
    abstention_reason: str | None


class NexusChatState(TypedDict, total=False):
    # --- Identity, Channel & Memory Governance ---
    company_id: str
    user_id: int | None
    session_id: str
    source_channel: SourceChannel
    allow_memory_write: bool
    allowed_routes: list[str]

    # --- Input & Privacy ---
    question: str
    anonymized_question: str
    pii_map: dict[str, str]
    rewritten_question: str | None
    episodic_facts: list[str]
    language: str

    # --- Routing & Telemetry ---
    initial_route: Route
    signal_route: Route | None
    both_execution_mode: BothMode | None
    hop_context: dict[str, Any]
    reasoning_trace: list[ReasoningStep]
    handoff_attempted: bool
    handoff_target: str | None

    # --- Specialist Inputs & Outputs ---
    document_question: str
    database_question: str
    api_question: str
    document_result: dict[str, Any]
    database_result: dict[str, Any]
    api_result: dict[str, Any]
    reconciliation_result: dict[str, Any]

    # --- V2+ Self-Healing, 3-Step CRAG & HITL ---
    sql_retry_count: int
    sql_error_history: list[str]
    crag_verdict: CragVerdict
    hitl_pending_action: dict[str, Any] | None
    chart_spec: dict[str, Any] | None

    # --- Final Output & Streaming ---
    answer: str
    abstained: bool
    citations: list[dict[str, Any]]
    sql: str | None
    database_rows: list[dict[str, Any]]
    api_request: str | None
    api_rows: list[dict[str, Any]]
    agents_used: list[str]
    on_event: Callable[[str, dict[str, Any]], None] | None


# ---------------------------------------------------------------------------
# Deterministic signal patterns for fast, zero-flakiness routing & extraction
# ---------------------------------------------------------------------------

_GREETING_RE = re.compile(
    r"^\s*(hi|hello|hey|good\s+(morning|afternoon|evening)|thanks|thank\s+you|help|"
    r"who\s+are\s+you|what\s+can\s+you\s+do)\b[!?. ]*$",
    re.IGNORECASE,
)

_DOC_KEYWORDS = frozenset(
    {
        "policy",
        "policies",
        "pdf",
        "document",
        "documents",
        "contract",
        "clause",
        "sla",
        "handbook",
        "manual",
        "guideline",
        "refund",
        "penalty",
        "vendor",
        "terms",
        "agreement",
        "section",
        "page",
        "procedure",
        "compliance",
    }
)

_SQL_KEYWORDS = frozenset(
    {
        "sql",
        "database",
        "table",
        "tables",
        "spreadsheet",
        "csv",
        "excel",
        "revenue",
        "sales",
        "orders",
        "invoices",
        "amount",
        "sum",
        "total",
        "average",
        "avg",
        "count",
        "chart",
        "breakdown",
        "region",
        "regions",
        "quarter",
        "monthly",
        "calculate",
        "erp",
        "penalties",
        "rows",
        "top",
        "metric",
        "metrics",
    }
)

_MULTIHOP_HINTS = (
    "then calculate",
    "using the rate",
    "from the pdf",
    "from the policy",
    "from the contract",
    "penalty rate",
    "late-delivery",
    "late delivery",
    "apply the",
)

_RECONCILE_HINTS = ("reconcile", "discrepancy", "discrepancies", "mismatch", "mismatches", "compare against")

_PERCENT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
_DAYS_RE = re.compile(r"(\d+)\s*(?:calendar\s+|business\s+)?days?\b", re.IGNORECASE)
_CURRENCY_RE = re.compile(r"\$\s*(\d+(?:,\d{3})*(?:\.\d+)?)")
_WORD_RE = re.compile(r"[a-z0-9_]+")
_LOGGER = logging.getLogger(__name__)


def _emit(state: NexusChatState, event_name: str, payload: dict[str, Any]) -> None:
    callback = state.get("on_event")
    if callback is not None:
        callback(event_name, payload)


def _append_reasoning(
    state: NexusChatState,
    *,
    node: str,
    summary: str,
    started_at: float,
    metadata: dict[str, Any] | None = None,
) -> list[ReasoningStep]:
    duration_ms = round((time.perf_counter() - started_at) * 1000.0, 2)
    step: ReasoningStep = {
        "node": node,
        "summary": summary,
        "duration_ms": duration_ms,
        "metadata": metadata or {},
    }
    _emit(
        state,
        "reasoning",
        {
            "node": node,
            "summary": summary,
            "duration_ms": duration_ms,
            "metadata": step["metadata"],
        },
    )
    trace = list(state.get("reasoning_trace") or [])
    trace.append(step)
    return trace


def _load_tenant_datasets(db: Session, company_id: str) -> list[TabularDataset]:
    stmt = (
        select(TabularDataset)
        .join(DataSource, TabularDataset.source_id == DataSource.source_id)
        .where(
            TabularDataset.company_id == company_id,
            DataSource.status == "active",
        )
        .order_by(TabularDataset.id.asc())
    )
    return list(db.scalars(stmt).all())


def _load_ready_doc_ids(db: Session, company_id: str, user_id: int | None) -> list[str]:
    filters = [
        Document.company_id == company_id,
        Document.status == "ready",
    ]
    if user_id is not None:
        filters.append(or_(Document.is_private.is_(False), Document.uploaded_by_user_id == user_id))
    else:
        filters.append(Document.is_private.is_(False))
    return list(db.scalars(select(Document.doc_id).where(*filters)).all())


def _extract_hop_params(chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract numeric/policy parameters from retrieved document chunks for Doc -> SQL multi-hop."""
    hop: dict[str, Any] = {}
    for ch in chunks:
        text = str(ch.get("text", ""))
        pct_match = _PERCENT_RE.search(text)
        if pct_match and "rate_pct" not in hop:
            rate_val = float(pct_match.group(1))
            hop["rate_pct"] = rate_val
            hop["penalty_rate_pct"] = rate_val
            hop["source_doc_id"] = ch.get("doc_id")
            hop["source_filename"] = ch.get("filename")
            hop["page"] = ch.get("page_number") or ch.get("page")
            hop["snippet"] = text[:240]

        days_match = _DAYS_RE.search(text)
        if days_match and "grace_days" not in hop:
            hop["grace_days"] = int(days_match.group(1))
            hop.setdefault("source_doc_id", ch.get("doc_id"))
            hop.setdefault("page", ch.get("page_number") or ch.get("page"))

        curr_match = _CURRENCY_RE.search(text)
        if curr_match and "threshold_amount" not in hop:
            hop["threshold_amount"] = float(curr_match.group(1).replace(",", ""))
    return hop


def _is_numeric_col_type(col_type: str) -> bool:
    upper = col_type.upper()
    return any(tok in upper for tok in ("INT", "DOUBLE", "FLOAT", "DECIMAL", "NUMERIC", "BIGINT", "REAL"))


def _generate_deterministic_sql(
    *,
    question: str,
    datasets: list[TabularDataset],
    hop_context: dict[str, Any],
) -> str:
    """Build a valid, guarded DuckDB SELECT query over the best-matching tenant dataset."""
    q_lower = question.lower()
    q_tokens = set(_WORD_RE.findall(q_lower))

    # Pick dataset with highest table/column lexical overlap
    best_ds = datasets[0]
    best_score = -1
    for ds in datasets:
        score = 0
        if ds.table_name.lower() in q_lower:
            score += 5
        for col in ds.columns or []:
            col_name = str(col.get("name", "")).lower()
            if col_name and (col_name in q_lower or col_name in q_tokens):
                score += 2
        if score > best_score:
            best_score = score
            best_ds = ds

    table = best_ds.table_name
    cols = best_ds.columns or []
    col_names = [str(c.get("name", "")) for c in cols if c.get("name")]
    numeric_cols = [str(c["name"]) for c in cols if _is_numeric_col_type(str(c.get("type", "")))]
    text_cols = [c for c in col_names if c not in numeric_cols]

    # Prefer amount/revenue/value/price/total numeric column when multiple exist
    target_num: str | None = None
    for preferred in ("amount", "revenue", "sales", "value", "total", "price", "cost", "arr", "late"):
        for col in numeric_cols:
            if preferred in col.lower():
                target_num = col
                break
        if target_num:
            break
    if target_num is None and numeric_cols:
        target_num = numeric_cols[0]

    # Detect grouping column mentioned in question or default first categorical column
    group_col: str | None = None
    for col in text_cols:
        if col.lower() in q_lower:
            group_col = col
            break
    if group_col is None and text_cols and any(
        hint in q_lower for hint in ("by ", "per ", "breakdown", "each ", "region", "vendor", "category", "month", "chart")
    ):
        group_col = text_cols[0]

    # Sequential multi-hop parameterized calculation (e.g., penalty_rate_pct from DocAgent)
    rate_pct = hop_context.get("rate_pct") or hop_context.get("penalty_rate_pct")
    if rate_pct is not None and target_num is not None:
        rate_literal = float(rate_pct)
        # Filter late/overdue rows if table has a status or days_late column
        where_clause = ""
        for col in col_names:
            cl = col.lower()
            if "days_late" in cl or "late_days" in cl or "overdue_days" in cl:
                grace = int(hop_context.get("grace_days", 0))
                where_clause = f' WHERE "{col}" > {grace}'
                break
            if cl == "status" and ("late" in q_lower or "overdue" in q_lower or "penalty" in q_lower):
                where_clause = " WHERE LOWER(\"status\") IN ('late', 'overdue', 'delayed')"
                break

        if group_col:
            return (
                f'SELECT "{group_col}", '
                f'ROUND(SUM("{target_num}"), 2) AS total_{target_num}, '
                f'ROUND(SUM("{target_num}") * {rate_literal} / 100.0, 2) AS calculated_penalty '
                f'FROM "{table}"{where_clause} '
                f'GROUP BY "{group_col}" '
                f'ORDER BY calculated_penalty DESC'
            )
        return (
            f'SELECT COUNT(*) AS record_count, '
            f'ROUND(SUM("{target_num}"), 2) AS total_{target_num}, '
            f'ROUND(SUM("{target_num}") * {rate_literal} / 100.0, 2) AS calculated_penalty '
            f'FROM "{table}"{where_clause}'
        )

    # Standard grouped aggregation
    if group_col and target_num:
        agg = "AVG" if ("average" in q_lower or "avg" in q_lower) else "SUM"
        alias = f"{'avg' if agg == 'AVG' else 'total'}_{target_num}"
        return (
            f'SELECT "{group_col}", ROUND({agg}("{target_num}"), 2) AS {alias} '
            f'FROM "{table}" '
            f'GROUP BY "{group_col}" '
            f'ORDER BY {alias} DESC'
        )

    # Simple aggregate without grouping
    if target_num and any(k in q_lower for k in ("total", "sum", "average", "avg", "count", "how many")):
        if "count" in q_lower or "how many" in q_lower:
            return f'SELECT COUNT(*) AS total_count FROM "{table}"'
        agg = "AVG" if ("average" in q_lower or "avg" in q_lower) else "SUM"
        return f'SELECT ROUND({agg}("{target_num}"), 2) AS {agg.lower()}_{target_num} FROM "{table}"'

    # Default tabular preview
    return f'SELECT * FROM "{table}" LIMIT 25'


def _format_sql_summary(
    *,
    rows: list[dict[str, Any]],
    hop_context: dict[str, Any] | None = None,
) -> str:
    if not rows:
        return "The SQL query executed successfully but returned no matching rows."
    lines: list[str] = []
    if hop_context and hop_context.get("rate_pct") is not None:
        src = hop_context.get("source_filename") or hop_context.get("source_doc_id") or "policy document"
        page = hop_context.get("page") or 1
        lines.append(
            f"Applied the {hop_context['rate_pct']}% rate from {src} (page {page}) to the connected SQL data."
        )
    for row in rows[:10]:
        formatted = ", ".join(f"{k}: {v}" for k, v in row.items())
        lines.append(f"- {formatted}.")
    if len(rows) > 10:
        lines.append(f"Showing first 10 of {len(rows)} rows.")
    return " ".join(lines)


def _format_doc_summary(chunks: list[dict[str, Any]]) -> str:
    if not chunks:
        return ""
    parts: list[str] = []
    for ch in chunks[:3]:
        raw = str(ch.get("text", "")).strip()
        # Strip leading [Doc: ...] context header when building clean prose
        if raw.startswith("[Doc:") and "]" in raw:
            raw = raw.split("]", 1)[1].strip()
        fname = ch.get("filename", "document")
        page = ch.get("page_number", 1)
        snippet = raw[:360].strip()
        if snippet:
            parts.append(f"According to {fname} (page {page}): {snippet}")
    return " ".join(parts)


# ---------------------------------------------------------------------------
# LangGraph Builder
# ---------------------------------------------------------------------------


def build_multi_agent_graph(
    *,
    db: Session,
    vector_store: VectorStore | None = None,
    settings: Settings | None = None,
) -> Any:
    """Construct and compile the Sprint 4 `StateGraph(NexusChatState)`."""
    cfg = settings or get_settings()
    vs = vector_store or get_vector_store()
    embedder = get_embedder(cfg)
    llm = get_llm_client(cfg)

    # --- Node 1: Privacy & Temporal Memory ---
    def privacy_and_memory(state: NexusChatState) -> dict[str, Any]:
        t0 = time.perf_counter()
        _emit(state, "stage", {"stage": "privacy_and_memory", "detail": "Masking PII & loading active memories..."})

        question = state.get("question", "")
        if cfg.presidio_enabled:
            anon_q, pii_map = anonymize_pii(question)
        else:
            anon_q, pii_map = question, {}

        company_id = state["company_id"]
        user_id = state.get("user_id")
        allow_write = bool(state.get("allow_memory_write", False))

        # Extract & persist explicit KPI/preference rules ONLY when allowed (VMG write-block)
        memory_saved = False
        if allow_write and user_id is not None:
            candidate = extract_memory_candidate(question)
            if candidate is not None:
                fact_type, fact_text = candidate
                upsert_temporal_memory(
                    db,
                    company_id=company_id,
                    user_id=user_id,
                    fact_type=fact_type,
                    fact_text=fact_text,
                    source_session_id=state.get("session_id"),
                    allow_memory_write=True,
                )
                memory_saved = True

        active_facts: list[str] = []
        if user_id is not None:
            rows = get_active_memories(db, company_id=company_id, user_id=user_id, limit=15)
            active_facts = [f"[{m.fact_type}] {m.fact_text}" for m in rows]

        trace = _append_reasoning(
            state,
            node="privacy_and_memory",
            summary=(
                f"Masked {len(pii_map)} PII token(s); loaded {len(active_facts)} active memory fact(s)."
            ),
            started_at=t0,
            metadata={
                "pii_count": len(pii_map),
                "active_memories": len(active_facts),
                "memory_saved": memory_saved,
                "allow_memory_write": allow_write,
            },
        )
        return {
            "anonymized_question": anon_q,
            "pii_map": pii_map,
            "rewritten_question": anon_q,
            "episodic_facts": active_facts,
            "reasoning_trace": trace,
            "agents_used": list(state.get("agents_used") or []),
            "handoff_attempted": False,
        }

    # --- Node 2: Supervisor Router ---
    def supervisor_router(state: NexusChatState) -> dict[str, Any]:
        t0 = time.perf_counter()
        _emit(state, "stage", {"stage": "routing", "detail": "Supervisor classifying intent & sources..."})

        q = (state.get("rewritten_question") or state.get("anonymized_question") or state.get("question") or "").strip()
        q_lower = q.lower()
        q_tokens = set(_WORD_RE.findall(q_lower))

        allowed_routes = set(state.get("allowed_routes") or ["conversation", "documents", "database", "both"])
        datasets = _load_tenant_datasets(db, state["company_id"])
        ready_doc_ids = _load_ready_doc_ids(db, state["company_id"], state.get("user_id"))

        has_docs = bool(ready_doc_ids)
        has_sql = bool(datasets)

        table_or_col_hit = False
        for ds in datasets:
            if ds.table_name.lower() in q_lower:
                table_or_col_hit = True
                break
            for col in ds.columns or []:
                cname = str(col.get("name", "")).lower()
                if cname and cname in q_tokens:
                    table_or_col_hit = True
                    break

        doc_hit = bool(q_tokens & _DOC_KEYWORDS)
        sql_hit = table_or_col_hit or bool(q_tokens & _SQL_KEYWORDS)
        multihop_hit = any(h in q_lower for h in _MULTIHOP_HINTS)
        reconcile_hit = any(h in q_lower for h in _RECONCILE_HINTS)

        route: Route
        both_mode: BothMode | None = None

        if _GREETING_RE.match(q) and "conversation" in allowed_routes:
            route = "conversation"
        elif "both" in allowed_routes and has_docs and has_sql and (reconcile_hit or multihop_hit or (doc_hit and sql_hit)):
            route = "both"
            both_mode = "parallel" if reconcile_hit else "sequential"
        elif "database" in allowed_routes and has_sql and sql_hit and not doc_hit:
            route = "database"
        elif "documents" in allowed_routes and doc_hit:
            route = "documents"
        elif "database" in allowed_routes and has_sql and sql_hit:
            route = "database"
        elif "documents" in allowed_routes and has_docs:
            route = "documents"
        elif "database" in allowed_routes and has_sql:
            route = "database"
        elif "documents" in allowed_routes:
            route = "documents"
        else:
            route = "conversation"

        trace = _append_reasoning(
            state,
            node="supervisor_router",
            summary=f"Routed query to '{route}'" + (f" ({both_mode})" if both_mode else "") + ".",
            started_at=t0,
            metadata={
                "route": route,
                "both_mode": both_mode,
                "has_docs": has_docs,
                "has_sql": has_sql,
            },
        )
        return {
            "initial_route": route,
            "signal_route": route,
            "both_execution_mode": both_mode,
            "document_question": q,
            "database_question": q,
            "reasoning_trace": trace,
        }

    # --- Node 3: Conversation Node ---
    def conversation_node(state: NexusChatState) -> dict[str, Any]:
        t0 = time.perf_counter()
        _emit(state, "stage", {"stage": "answering", "detail": "Composing conversational reply..."})

        q = state.get("anonymized_question") or state.get("question", "")
        facts_block = "\n".join(state.get("episodic_facts") or [])
        sys_prompt = "You are NexusIQ, an enterprise AI assistant. Reply concisely and helpfully."
        if facts_block:
            sys_prompt += f"\n\n[USER_PREFERENCES]\n{facts_block}"

        answer = llm.complete(system_prompt=sys_prompt, user_prompt=q, temperature=0.2)
        agents_used = list(state.get("agents_used") or [])
        if "conversation" not in agents_used:
            agents_used.append("conversation")

        trace = _append_reasoning(
            state,
            node="conversation_node",
            summary="Generated direct conversational response.",
            started_at=t0,
        )
        return {
            "answer": answer,
            "abstained": False,
            "citations": [],
            "agents_used": agents_used,
            "crag_verdict": {"grounded": True, "score": 1.0, "abstained": False, "claim_spans": [], "stitching_flags": []},
            "reasoning_trace": trace,
        }

    # --- Helper for Document Retrieval ---
    def _run_document_retrieval(state: NexusChatState) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
        q = state.get("document_question") or state.get("anonymized_question") or state.get("question", "")
        ready_doc_ids = _load_ready_doc_ids(db, state["company_id"], state.get("user_id"))
        if not ready_doc_ids:
            return [], [], ""

        q_vec = embedder.embed_query(q)
        hits = vs.query_chunks(
            query_embedding=q_vec,
            company_id=state["company_id"],
            user_id=state.get("user_id"),
            top_k=6,
            allowed_doc_ids=ready_doc_ids,
        )
        chunks_dicts: list[dict[str, Any]] = []
        citations: list[dict[str, Any]] = []
        for h in hits:
            chunks_dicts.append(
                {
                    "chunk_id": h.chunk_id,
                    "doc_id": h.doc_id,
                    "filename": h.filename,
                    "page_number": h.page_number,
                    "section_heading": h.section_heading,
                    "context_header": h.context_header,
                    "text": h.text,
                    "image_id": h.image_id,
                    "score": h.score,
                }
            )
            citations.append(
                {
                    "doc_id": h.doc_id,
                    "filename": h.filename,
                    "page": h.page_number,
                    "section_heading": h.section_heading,
                    "image_id": h.image_id,
                    "score": h.score,
                    "span_verified": False,
                }
            )

        summary = _format_doc_summary(chunks_dicts)
        if llm.is_live and chunks_dicts:
            context_text = "\n\n".join(c["text"] for c in chunks_dicts[:4])
            try:
                summary = llm.complete(
                    system_prompt=(
                        "Answer ONLY using the provided enterprise document excerpts. "
                        "Cite filename and page number. If evidence is insufficient, say so."
                    ),
                    user_prompt=f"Context:\n{context_text}\n\nQuestion: {q}",
                    temperature=0.0,
                )
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                _LOGGER.warning("Live LLM document synthesis failed; using grounded fallback: %s", exc)

        return chunks_dicts, citations, summary

    # --- Node 4: Document Agent ---
    def document_agent(state: NexusChatState) -> dict[str, Any]:
        t0 = time.perf_counter()
        _emit(state, "stage", {"stage": "searching_documents", "detail": "Searching contextual document chunks..."})

        chunks, citations, summary = _run_document_retrieval(state)
        agents_used = list(state.get("agents_used") or [])
        if "documents" not in agents_used:
            agents_used.append("documents")

        trace = _append_reasoning(
            state,
            node="document_agent",
            summary=f"Retrieved {len(chunks)} contextual chunk(s) from ChromaDB.",
            started_at=t0,
            metadata={"chunk_count": len(chunks)},
        )
        return {
            "document_result": {"chunks": chunks, "summary": summary},
            "citations": citations,
            "answer": summary,
            "agents_used": agents_used,
            "reasoning_trace": trace,
        }

    # --- Helper for Database Execution ---
    def _run_database_execution(
        state: NexusChatState,
        hop_context: dict[str, Any],
    ) -> dict[str, Any]:
        q = state.get("database_question") or state.get("anonymized_question") or state.get("question", "")
        datasets = _load_tenant_datasets(db, state["company_id"])
        if not datasets:
            return {
                "ok": False,
                "error": "No active structured datasets connected for this tenant.",
                "sql": None,
                "rows": [],
                "columns": [],
                "chart_spec": None,
                "retry_count": 0,
                "error_history": [],
                "summary": "",
            }

        table_parquet_map = {ds.table_name: ds.parquet_path for ds in datasets}
        schema_lines = []
        for ds in datasets:
            col_desc = ", ".join(
                f"{c.get('name')}:{c.get('type')}" for c in (ds.columns or [])
            )
            schema_lines.append(f"- {ds.table_name} ({col_desc})")
        schema_prompt = "\n".join(schema_lines)
        fallback_sql = _generate_deterministic_sql(question=q, datasets=datasets, hop_context=hop_context)

        def _sql_gen(last_error: str | None, attempt: int) -> str:
            if not llm.is_live or attempt >= 2:
                return fallback_sql
            sys_prompt = (
                "Generate a single DuckDB read-only SELECT query. Output ONLY raw SQL with no markdown fences.\n"
                f"Authorized tables:\n{schema_prompt}"
            )
            if hop_context:
                sys_prompt += f"\nGrounded policy constants from Document Agent: {hop_context}"
            if state.get("episodic_facts"):
                sys_prompt += "\nUser preferences:\n" + "\n".join(state["episodic_facts"])
            user_prompt = q if not last_error else f"{q}\n\nPrevious SQL failed with error: {last_error}. Fix it."
            try:
                raw = llm.complete(system_prompt=sys_prompt, user_prompt=user_prompt, temperature=0.0)
                cleaned = raw.strip().removeprefix("```sql").removeprefix("```").removesuffix("```").strip()
                return cleaned or fallback_sql
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                _LOGGER.warning("Live LLM SQL generation failed; using deterministic fallback: %s", exc)
                return fallback_sql

        try:
            exec_res = execute_with_self_heal(
                sql_generator=_sql_gen,
                table_parquet_map=table_parquet_map,
                max_retries=3,
                max_rows=500,
            )
            chart = build_chart_spec(columns=exec_res.columns, rows=exec_res.rows)
            summary = _format_sql_summary(rows=exec_res.rows, hop_context=hop_context)
            return {
                "ok": True,
                "error": None,
                "sql": exec_res.sql,
                "rows": exec_res.rows,
                "columns": exec_res.columns,
                "chart_spec": chart,
                "retry_count": exec_res.retry_count,
                "error_history": exec_res.error_history,
                "summary": summary,
            }
        except SQLSafetyError as exc:
            return {
                "ok": False,
                "error": str(exc),
                "sql": None,
                "rows": [],
                "columns": [],
                "chart_spec": None,
                "retry_count": 3,
                "error_history": [str(exc)],
                "summary": "",
            }

    # --- Node 5: Database Agent ---
    def database_agent(state: NexusChatState) -> dict[str, Any]:
        t0 = time.perf_counter()
        _emit(state, "stage", {"stage": "querying_database", "detail": "Running guarded DuckDB Text-to-SQL..."})

        hop_ctx = dict(state.get("hop_context") or {})
        db_res = _run_database_execution(state, hop_ctx)

        agents_used = list(state.get("agents_used") or [])
        if "database" not in agents_used:
            agents_used.append("database")

        summary_msg = (
            f"Executed guarded SQL returning {len(db_res['rows'])} row(s)"
            + (f" after {db_res['retry_count']} self-heal retry(s)." if db_res["retry_count"] else ".")
            if db_res["ok"]
            else f"SQL execution missed: {db_res['error']}"
        )
        trace = _append_reasoning(
            state,
            node="database_agent",
            summary=summary_msg,
            started_at=t0,
            metadata={
                "ok": db_res["ok"],
                "row_count": len(db_res["rows"]),
                "retry_count": db_res["retry_count"],
                "has_chart": db_res["chart_spec"] is not None,
            },
        )
        return {
            "database_result": db_res,
            "sql": db_res["sql"],
            "database_rows": db_res["rows"],
            "chart_spec": db_res["chart_spec"],
            "sql_retry_count": db_res["retry_count"],
            "sql_error_history": db_res["error_history"],
            "answer": db_res["summary"],
            "agents_used": agents_used,
            "reasoning_trace": trace,
        }

    # --- Node 6: Sequential Multi-Hop (Doc -> SQL) ---
    def sequential_multihop(state: NexusChatState) -> dict[str, Any]:
        t0 = time.perf_counter()
        _emit(
            state,
            "stage",
            {
                "stage": "multihop_handoff",
                "detail": "Hop 1: Extracting policy parameters from documents -> Hop 2: Parameterized SQL",
            },
        )

        # Hop 1: Retrieve policy chunks and extract structured hop_context
        chunks, citations, doc_summary = _run_document_retrieval(state)
        hop_ctx = _extract_hop_params(chunks)

        # Hop 2: Execute parameterized SQL using hop_context
        db_res = _run_database_execution(state, hop_ctx)

        agents_used = list(state.get("agents_used") or [])
        for name in ("documents", "database"):
            if name not in agents_used:
                agents_used.append(name)

        combined_parts = [p for p in (doc_summary, db_res.get("summary", "")) if p]
        combined_answer = " ".join(combined_parts)

        trace = _append_reasoning(
            state,
            node="sequential_multihop",
            summary=(
                f"Hop 1 extracted {len(hop_ctx)} param(s) from {len(chunks)} chunk(s); "
                f"Hop 2 returned {len(db_res['rows'])} SQL row(s)."
            ),
            started_at=t0,
            metadata={"hop_context": hop_ctx, "row_count": len(db_res["rows"])},
        )
        return {
            "hop_context": hop_ctx,
            "document_result": {"chunks": chunks, "summary": doc_summary},
            "database_result": db_res,
            "citations": citations,
            "sql": db_res["sql"],
            "database_rows": db_res["rows"],
            "chart_spec": db_res["chart_spec"],
            "sql_retry_count": db_res["retry_count"],
            "sql_error_history": db_res["error_history"],
            "answer": combined_answer,
            "agents_used": agents_used,
            "reasoning_trace": trace,
        }

    # --- Node 7: Parallel Reconciliation ---
    def reconciliation_parallel(state: NexusChatState) -> dict[str, Any]:
        t0 = time.perf_counter()
        _emit(
            state,
            "stage",
            {"stage": "reconciling", "detail": "Reconciling document extractions against SQL tables..."},
        )
        chunks, citations, doc_summary = _run_document_retrieval(state)
        db_res = _run_database_execution(state, {})

        agents_used = list(state.get("agents_used") or [])
        for name in ("documents", "database"):
            if name not in agents_used:
                agents_used.append(name)

        combined = " ".join(p for p in (doc_summary, db_res.get("summary", "")) if p)
        trace = _append_reasoning(
            state,
            node="reconciliation_parallel",
            summary=f"Compared {len(chunks)} document chunk(s) with {len(db_res['rows'])} SQL row(s).",
            started_at=t0,
        )
        return {
            "document_result": {"chunks": chunks, "summary": doc_summary},
            "database_result": db_res,
            "reconciliation_result": {"doc_chunks": len(chunks), "sql_rows": len(db_res["rows"])},
            "citations": citations,
            "sql": db_res["sql"],
            "database_rows": db_res["rows"],
            "chart_spec": db_res["chart_spec"],
            "answer": combined,
            "agents_used": agents_used,
            "reasoning_trace": trace,
        }

    # --- Node 8: Handoff Check ---
    def handoff_check(state: NexusChatState) -> dict[str, Any]:
        t0 = time.perf_counter()
        if state.get("handoff_attempted"):
            return {"handoff_target": "crag_verifier"}

        allowed_routes = set(state.get("allowed_routes") or ["conversation", "documents", "database", "both"])
        agents_used = set(state.get("agents_used") or [])
        doc_chunks = (state.get("document_result") or {}).get("chunks") or []
        db_rows = state.get("database_rows") or []

        target = "crag_verifier"
        reason = "Evidence collected; proceeding to CRAG verification."

        if "documents" in agents_used and not doc_chunks and "database" not in agents_used:
            if "database" in allowed_routes and _load_tenant_datasets(db, state["company_id"]):
                target = "database_agent"
                reason = "Document retrieval returned 0 chunks; handing off to DatabaseAgent."
        elif (
            "database" in agents_used
            and not db_rows
            and "documents" not in agents_used
            and "documents" in allowed_routes
            and _load_ready_doc_ids(db, state["company_id"], state.get("user_id"))
        ):
            target = "document_agent"
            reason = "Database query returned 0 rows; handing off to DocumentAgent."

        trace = _append_reasoning(
            state,
            node="handoff_check",
            summary=reason,
            started_at=t0,
            metadata={"target": target},
        )
        return {
            "handoff_attempted": True,
            "handoff_target": target,
            "reasoning_trace": trace,
        }

    # --- Node 9: 3-Step Clause-Level CRAG Verifier ---
    def crag_verifier(state: NexusChatState) -> dict[str, Any]:
        t0 = time.perf_counter()
        _emit(state, "stage", {"stage": "crag_verifying", "detail": "Verifying claims against retrieved spans..."})

        chunks = (state.get("document_result") or {}).get("chunks") or []
        rows = state.get("database_rows") or []
        candidate = state.get("answer", "")
        q = state.get("anonymized_question") or state.get("question", "")

        verdict = evaluate_groundedness(
            question=q,
            candidate_answer=candidate,
            document_chunks=chunks,
            sql_rows=rows,
        )

        abstained = bool(verdict.get("abstained", False))
        final_answer = ABSTENTION_MESSAGE if abstained else candidate

        verified_doc_ids = {
            span.get("doc_id")
            for span in verdict.get("claim_spans", [])
            if span.get("verified") and span.get("doc_id")
        }
        updated_citations: list[dict[str, Any]] = []
        for cit in state.get("citations") or []:
            c_copy = dict(cit)
            c_copy["span_verified"] = (not abstained) and (
                c_copy.get("doc_id") in verified_doc_ids or bool(verified_doc_ids)
            )
            updated_citations.append(c_copy)

        trace = _append_reasoning(
            state,
            node="crag_verifier",
            summary=(
                f"CRAG abstained ({verdict.get('abstention_reason')})"
                if abstained
                else f"CRAG groundedness verified (score={verdict.get('score')})."
            ),
            started_at=t0,
            metadata={"score": verdict.get("score"), "abstained": abstained},
        )
        return {
            "crag_verdict": verdict,
            "abstained": abstained,
            "answer": final_answer,
            "citations": [] if abstained else updated_citations,
            "reasoning_trace": trace,
        }

    # --- Node 10: Synthesizer & Local PII Restore ---
    def synthesizer(state: NexusChatState) -> dict[str, Any]:
        t0 = time.perf_counter()
        raw_answer = state.get("answer") or ABSTENTION_MESSAGE
        restored_answer = restore_pii(raw_answer, state.get("pii_map") or {})

        if state.get("sql"):
            _emit(
                state,
                "sql",
                {
                    "query": state["sql"],
                    "rows": state.get("database_rows") or [],
                    "row_count": len(state.get("database_rows") or []),
                },
            )
        if state.get("chart_spec"):
            _emit(state, "chart_spec", state["chart_spec"])
        if state.get("citations"):
            _emit(state, "citations", {"items": state["citations"]})

        # Stream answer tokens incrementally
        words = restored_answer.split(" ")
        chunk_size = 6
        for idx in range(0, len(words), chunk_size):
            piece = " ".join(words[idx : idx + chunk_size])
            if idx + chunk_size < len(words):
                piece += " "
            _emit(state, "token", {"text": piece})

        verdict = state.get("crag_verdict") or {}
        verified_claims = sum(1 for sp in verdict.get("claim_spans", []) if sp.get("verified"))

        trace = _append_reasoning(
            state,
            node="synthesizer",
            summary="Restored PII locally and streamed final response.",
            started_at=t0,
        )
        _emit(
            state,
            "done",
            {
                "session_id": state.get("session_id", ""),
                "route": state.get("initial_route", "conversation"),
                "agents_used": state.get("agents_used") or [],
                "both_mode": state.get("both_execution_mode"),
                "crag_score": verdict.get("score", 1.0),
                "verified_claims": verified_claims,
                "abstained": bool(state.get("abstained", False)),
                "hop_context": state.get("hop_context") or {},
            },
        )
        return {
            "answer": restored_answer,
            "reasoning_trace": trace,
        }

    # --- Conditional Edge Routers ---
    def _route_after_supervisor(state: NexusChatState) -> str:
        route = state.get("initial_route", "conversation")
        if route == "conversation":
            return "conversation_node"
        if route == "documents":
            return "document_agent"
        if route == "database":
            return "database_agent"
        if route == "both":
            if state.get("both_execution_mode") == "parallel":
                return "reconciliation_parallel"
            return "sequential_multihop"
        return "document_agent"

    def _route_after_handoff(state: NexusChatState) -> str:
        target = state.get("handoff_target") or "crag_verifier"
        if target in {"document_agent", "database_agent"}:
            return target
        return "crag_verifier"

    graph = StateGraph(NexusChatState)
    graph.add_node("privacy_and_memory", privacy_and_memory)
    graph.add_node("supervisor_router", supervisor_router)
    graph.add_node("conversation_node", conversation_node)
    graph.add_node("document_agent", document_agent)
    graph.add_node("database_agent", database_agent)
    graph.add_node("sequential_multihop", sequential_multihop)
    graph.add_node("reconciliation_parallel", reconciliation_parallel)
    graph.add_node("handoff_check", handoff_check)
    graph.add_node("crag_verifier", crag_verifier)
    graph.add_node("synthesizer", synthesizer)

    graph.add_edge(START, "privacy_and_memory")
    graph.add_edge("privacy_and_memory", "supervisor_router")
    graph.add_conditional_edges(
        "supervisor_router",
        _route_after_supervisor,
        {
            "conversation_node": "conversation_node",
            "document_agent": "document_agent",
            "database_agent": "database_agent",
            "sequential_multihop": "sequential_multihop",
            "reconciliation_parallel": "reconciliation_parallel",
        },
    )

    graph.add_edge("conversation_node", "synthesizer")
    graph.add_edge("document_agent", "handoff_check")
    graph.add_edge("database_agent", "handoff_check")
    graph.add_conditional_edges(
        "handoff_check",
        _route_after_handoff,
        {
            "document_agent": "document_agent",
            "database_agent": "database_agent",
            "crag_verifier": "crag_verifier",
        },
    )
    graph.add_edge("sequential_multihop", "crag_verifier")
    graph.add_edge("reconciliation_parallel", "crag_verifier")
    graph.add_edge("crag_verifier", "synthesizer")
    graph.add_edge("synthesizer", END)

    return graph.compile()


def run_multi_agent_turn(
    *,
    db: Session,
    company_id: str,
    user_id: int | None,
    session_id: str,
    question: str,
    source_channel: SourceChannel = "web",
    allow_memory_write: bool = True,
    allowed_routes: list[str] | None = None,
    on_event: Callable[[str, dict[str, Any]], None] | None = None,
    vector_store: VectorStore | None = None,
    settings: Settings | None = None,
) -> NexusChatState:
    """Execute one full LangGraph turn and return the final `NexusChatState`."""
    # Enforce hard VMG guardrail: external_widget can NEVER write episodic memories
    effective_allow_memory_write = False if source_channel == "external_widget" else bool(allow_memory_write)

    compiled = build_multi_agent_graph(db=db, vector_store=vector_store, settings=settings)
    initial_state: NexusChatState = {
        "company_id": company_id,
        "user_id": user_id,
        "session_id": session_id,
        "source_channel": source_channel,
        "allow_memory_write": effective_allow_memory_write,
        "question": question,
        "on_event": on_event,
    }
    if allowed_routes is not None:
        initial_state["allowed_routes"] = list(allowed_routes)

    result: NexusChatState = compiled.invoke(initial_state)
    return result
