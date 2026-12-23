"""SQLAlchemy 2.0 Control Plane ORM models (`app_meta` schema — Sprint 1).

Sprint 1 establishes the multi-tenant security and governance foundation:
  - companies         : Root tenant registry + remote widget/platform JSON config
  - company_websites  : Per-tenant CORS / external widget origin allowlist
  - api_keys          : SHA-256 hashed external widget & channel bridge keys
  - users             : Tenant-scoped accounts with Argon2id password hashes & 4-role RBAC
  - refresh_tokens    : Rotated SHA-256 refresh sessions with family_id replay detection
  - audit_logs        : Append-only immutable operational & security ledger
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import APP_META_SCHEMA, Base, utc_now

# Native JSONB on PostgreSQL; standard JSON on SQLite for fast in-memory unit tests.
JSON_VARIANT = JSON().with_variant(JSONB(), "postgresql")


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    users: Mapped[list[User]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    websites: Mapped[list[CompanyWebsite]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    api_keys: Mapped[list[ApiKey]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )


class CompanyWebsite(Base):
    __tablename__ = "company_websites"
    __table_args__ = (
        UniqueConstraint("company_id", "domain", name="uq_company_websites_company_domain"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.companies.company_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    company: Mapped[Company] = relationship(back_populates="websites")


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.companies.company_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    company: Mapped[Company] = relationship(back_populates="api_keys")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.companies.company_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="viewer", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    company: Mapped[Company] = relationship(back_populates="users")
    refresh_tokens: Mapped[list[RefreshToken]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(f"{APP_META_SCHEMA}.users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    family_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(f"{APP_META_SCHEMA}.refresh_tokens.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="refresh_tokens")


class AuditLog(Base):
    """Append-only security & operational audit ledger (never UPDATE/DELETE)."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_company_created", "company_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.companies.company_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(f"{APP_META_SCHEMA}.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, default=dict, nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )


# ---------------------------------------------------------------------------
# Sprint 2: Async Document Ingestion, Page Map & Contextual Chunk Registry
# ---------------------------------------------------------------------------


class Document(Base):
    """Master registry of uploaded unstructured documents scoped by company_id."""

    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_company_status", "company_id", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.companies.company_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    doc_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048), index=True, nullable=True)
    content_type: Mapped[str] = mapped_column(
        String(120), default="application/octet-stream", nullable=False
    )
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    is_private: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    uploaded_by_user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(f"{APP_META_SCHEMA}.users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    ocr_status: Mapped[str] = mapped_column(String(32), default="none", nullable=False)
    num_pages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    pages: Mapped[list[DocumentPage]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    chunks: Mapped[list[DocumentChunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    jobs: Mapped[list[IngestionJob]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentPage(Base):
    """Exact page-boundary text and rendered thumbnail registry for visual citations."""

    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("doc_id", "page_number", name="uq_document_pages_doc_page"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    doc_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.documents.doc_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="native", nullable=False)
    section_heading: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    image_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    document: Mapped[Document] = relationship(back_populates="pages")


class DocumentChunk(Base):
    """Contextual chunk registry (P0 headers + P1 Admin Chunk Audit view)."""

    __tablename__ = "document_chunks"
    __table_args__ = (Index("ix_document_chunks_doc_page", "doc_id", "page_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chunk_id: Mapped[str] = mapped_column(String(96), unique=True, nullable=False)
    doc_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.documents.doc_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    company_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    section_heading: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    context_header: Mapped[str] = mapped_column(Text, default="", nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    enriched_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    embedding_json: Mapped[list[float] | None] = mapped_column(JSON_VARIANT, nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    embedding_dim: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    document: Mapped[Document] = relationship(back_populates="chunks")


class IngestionJob(Base):
    """Postgres-backed async job queue claimed via SELECT ... FOR UPDATE SKIP LOCKED."""

    __tablename__ = "ingestion_jobs"
    __table_args__ = (Index("ix_ingestion_jobs_status_created", "status", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.companies.company_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    job_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    doc_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.documents.doc_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    progress_pct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    progress_note: Mapped[str] = mapped_column(String(255), default="Queued", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    document: Mapped[Document] = relationship(back_populates="jobs")


# ---------------------------------------------------------------------------
# Sprint 3: Structured Data Sources, Fernet Vault Credentials & Business Glossary
# ---------------------------------------------------------------------------


class DataSource(Base):
    """Registered spreadsheet, read-only external SQL database, or declared REST API."""

    __tablename__ = "data_sources"
    __table_args__ = (Index("ix_data_sources_company_type", "company_id", "source_type"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.companies.company_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)  # tabular | database | api
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, default=dict, nullable=False)
    discovered_schema: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, default=dict, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    credential: Mapped[SourceCredential | None] = relationship(
        back_populates="source", cascade="all, delete-orphan", uselist=False
    )
    datasets: Mapped[list[TabularDataset]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    aliases: Mapped[list[SourceAlias]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )


class SourceCredential(Base):
    """Fernet-encrypted database/API secret (plaintext never returned in API responses)."""

    __tablename__ = "source_credentials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.data_sources.source_id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    auth_type: Mapped[str] = mapped_column(String(32), default="connection_url", nullable=False)
    scheme: Mapped[str] = mapped_column(String(32), default="fernet_v1", nullable=False)
    secret: Mapped[str] = mapped_column(Text, nullable=False)
    hint: Mapped[str] = mapped_column(String(64), default="••••••••", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    source: Mapped[DataSource] = relationship(back_populates="credential")


class TabularDataset(Base):
    """Cleaned Parquet sheet registered for embedded DuckDB analytical queries."""

    __tablename__ = "tabular_datasets"
    __table_args__ = (
        UniqueConstraint("company_id", "table_name", name="uq_tabular_datasets_company_table"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.companies.company_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    dataset_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    source_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.data_sources.source_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    table_name: Mapped[str] = mapped_column(String(128), nullable=False)
    original_sheet: Mapped[str] = mapped_column(String(128), default="Sheet1", nullable=False)
    parquet_path: Mapped[str] = mapped_column(String(512), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    columns: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_VARIANT, default=list, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    source: Mapped[DataSource] = relationship(back_populates="datasets")


class SourceAlias(Base):
    """Business glossary mapping domain terms (e.g., 'Net ARR') to tables/formulas."""

    __tablename__ = "source_aliases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.companies.company_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.data_sources.source_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    table_or_operation: Mapped[str] = mapped_column(String(128), nullable=False)
    alias: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    source: Mapped[DataSource] = relationship(back_populates="aliases")


# ---------------------------------------------------------------------------
# Sprint 4: LangGraph Chat History, Temporally Versioned Memory & HITL Gate
# ---------------------------------------------------------------------------


class ChatMessage(Base):
    """Persisted multi-agent chat turns with SQL, visual citations, chart & abstention metadata."""

    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("ix_chat_messages_company_session_created", "company_id", "session_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.companies.company_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    session_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(f"{APP_META_SCHEMA}.users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)  # user | assistant | system
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    route: Mapped[str | None] = mapped_column(String(32), nullable=True)
    both_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sql: Mapped[str | None] = mapped_column(Text, nullable=True)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_VARIANT, default=list, nullable=False
    )
    chart_spec: Mapped[dict[str, Any] | None] = mapped_column(JSON_VARIANT, nullable=True)
    abstained: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )


class UserMemory(Base):
    """Temporally versioned episodic user preferences & business definitions (V2+ P0)."""

    __tablename__ = "user_memories"
    __table_args__ = (
        Index("ix_user_memories_scope_active", "company_id", "user_id", "valid_to"),
        Index("ix_user_memories_scope_fact_type", "company_id", "user_id", "fact_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.companies.company_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(f"{APP_META_SCHEMA}.users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    fact_type: Mapped[str] = mapped_column(String(64), nullable=False)
    fact_text: Mapped[str] = mapped_column(Text, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    valid_to: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True, nullable=True
    )
    superseded_by: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(f"{APP_META_SCHEMA}.user_memories.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class HitlApproval(Base):
    """Human-in-the-Loop mutation approval checkpoint for write/external tool execution."""

    __tablename__ = "hitl_approvals"
    __table_args__ = (Index("ix_hitl_approvals_company_status", "company_id", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_META_SCHEMA}.companies.company_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(f"{APP_META_SCHEMA}.users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    action_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    thread_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False
    )  # pending | approved | rejected
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
