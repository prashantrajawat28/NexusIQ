"""Pydantic v2 request and response DTOs for Sprint 1 Control Plane routes.

Explicit output schemas ensure sensitive ORM columns (`password_hash`,
`token_hash`, encrypted credentials) are never serialized into API responses.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from app.core.permissions import Role

CompanyStatus = Literal["active", "suspended"]

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _validate_enterprise_email(value: str) -> str:
    """Validate and normalize email addresses including internal domains (.local, .internal, .test)."""
    cleaned = value.strip().lower()
    if len(cleaned) > 254 or not _EMAIL_RE.match(cleaned):
        raise ValueError("Invalid email address format.")
    return cleaned


EnterpriseEmail = Annotated[str, AfterValidator(_validate_enterprise_email)]


# --- System / Health ---

class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "unreachable"]
    runtime: dict[str, Any]


# --- Auth & Users ---

class LoginRequest(BaseModel):
    email: EnterpriseEmail
    password: str = Field(min_length=1, max_length=256)


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: str
    email: EnterpriseEmail
    full_name: str
    role: Role
    is_active: bool
    must_change_password: bool = False
    created_at: datetime
    updated_at: datetime


class AuthMeResponse(UserPublic):
    permissions: list[str]


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in_seconds: int
    user: AuthMeResponse


class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)


class UserCreateRequest(BaseModel):
    email: EnterpriseEmail
    full_name: str = Field(default="", max_length=255)
    password: str = Field(min_length=8, max_length=256)
    role: Role = "viewer"
    company_id: str | None = Field(
        default=None,
        description="Optional for super_admin cross-tenant creation; ignored/rejected for tenant admin.",
    )


class UserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    role: Role | None = None
    is_active: bool | None = None


# --- Multi-Tenant Companies (super_admin) ---

class CompanyCreateRequest(BaseModel):
    company_id: str = Field(
        min_length=2,
        max_length=64,
        pattern=r"^[a-z0-9][a-z0-9-]{1,63}$",
        description="URL-safe tenant slug (lowercase alphanumeric and hyphens).",
    )
    name: str = Field(min_length=2, max_length=255)
    config: dict[str, Any] = Field(default_factory=dict)


class CompanyUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    status: CompanyStatus | None = None
    config: dict[str, Any] | None = None


class CompanyPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: str
    name: str
    status: CompanyStatus
    config: dict[str, Any]
    created_at: datetime
    updated_at: datetime


# --- Immutable Audit Trail ---

class AuditLogPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: str
    actor_user_id: int | None
    actor_email: str
    action: str
    resource_type: str
    resource_id: str | None
    details: dict[str, Any]
    ip_address: str | None
    created_at: datetime


class AuditLogPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AuditLogPublic]


# --- Sprint 2: Documents, Async Ingestion Jobs & Contextual RAG ---

DocumentToggleStatus = Literal["ready", "disabled"]


class DocumentPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: str
    doc_id: str
    filename: str
    source_url: str | None = None
    content_type: str
    file_size_bytes: int
    status: str
    is_private: bool
    uploaded_by_user_id: int | None
    ocr_status: str
    num_pages: int
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class DocumentUploadResponse(BaseModel):
    doc_id: str
    job_id: str
    filename: str
    source_url: str | None = None
    status: str
    is_private: bool
    replaced_existing: bool = False


class DocumentImportUrlRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    is_private: bool = False


class DocumentStatusUpdate(BaseModel):
    status: DocumentToggleStatus


class DocumentChunkPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_id: str
    doc_id: str
    page_number: int
    chunk_index: int
    section_heading: str
    context_header: str
    raw_text: str
    image_id: str | None = None


class IngestionJobPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: str
    company_id: str
    doc_id: str
    status: str
    progress_pct: int
    progress_note: str
    error_message: str | None
    attempts: int
    locked_by: str | None
    heartbeat_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DocumentSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=6, ge=1, le=25)


class DocumentSearchHit(BaseModel):
    chunk_id: str
    doc_id: str
    filename: str
    page_number: int
    section_heading: str
    context_header: str
    text: str
    image_id: str | None
    score: float


class DocumentSearchResponse(BaseModel):
    query: str
    total_hits: int
    hits: list[DocumentSearchHit]


# --- Sprint 3: Data Sources, Parquet Datasets, Business Glossary & Guarded SQL ---

SourceToggleStatus = Literal["active", "disabled"]


class TabularDatasetPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dataset_id: str
    table_name: str
    original_sheet: str
    row_count: int
    columns: list[dict[str, Any]]
    created_at: datetime


class SourceAliasCreateRequest(BaseModel):
    table_or_operation: str = Field(min_length=1, max_length=128)
    alias: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=1000)


class SourceAliasPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_id: str
    table_or_operation: str
    alias: str
    description: str
    created_at: datetime


class DatabaseSourceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    connection_url: str = Field(min_length=8, max_length=2000)
    dialect: Literal["postgresql", "mysql", "mariadb", "mssql", "oracle", "sqlite"] = "postgresql"


class SourceStatusUpdate(BaseModel):
    status: SourceToggleStatus


class DataSourcePublic(BaseModel):
    source_id: str
    company_id: str
    name: str
    source_type: str
    status: str
    credential_hint: str | None = None
    discovered_schema: dict[str, Any]
    datasets: list[TabularDatasetPublic] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class SourceTestResponse(BaseModel):
    source_id: str
    ok: bool
    detail: str
    tables_discovered: list[str] = Field(default_factory=list)


class SQLQueryRequest(BaseModel):
    sql: str = Field(min_length=5, max_length=10000)
    max_rows: int = Field(default=500, ge=1, le=2000)


class SQLQueryResponse(BaseModel):
    sql: str
    referenced_tables: list[str]
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    chart_spec: dict[str, Any] | None = None


# --- Sprint 4: LangGraph Chat, SSE, Temporal Memory, HITL & External Widget ---


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    session_id: str | None = Field(default=None, max_length=64)


class ChatMessagePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: str
    role: str
    content: str
    route: str | None = None
    both_mode: str | None = None
    sql: str | None = None
    citations: list[dict[str, Any]] = Field(default_factory=list)
    chart_spec: dict[str, Any] | None = None
    abstained: bool = False
    created_at: datetime


class ChatSessionSummary(BaseModel):
    session_id: str
    title: str
    message_count: int
    last_message_at: datetime


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    route: str
    both_mode: str | None = None
    agents_used: list[str] = Field(default_factory=list)
    sql: str | None = None
    database_rows: list[dict[str, Any]] = Field(default_factory=list)
    chart_spec: dict[str, Any] | None = None
    citations: list[dict[str, Any]] = Field(default_factory=list)
    abstained: bool = False
    crag_verdict: dict[str, Any] = Field(default_factory=dict)
    hop_context: dict[str, Any] = Field(default_factory=dict)
    reasoning_trace: list[dict[str, Any]] = Field(default_factory=list)


class HitlApproveRequest(BaseModel):
    action_id: str = Field(min_length=1, max_length=64)
    decision: Literal["approved", "rejected"]
    edited_payload: dict[str, Any] | None = None


class HitlApprovalPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    action_id: str
    thread_id: str
    tool_name: str
    payload: dict[str, Any]
    status: str
    created_at: datetime
    updated_at: datetime


class UserMemoryCreateRequest(BaseModel):
    fact_type: str = Field(min_length=1, max_length=64)
    fact_text: str = Field(min_length=1, max_length=2000)
    source_session_id: str | None = Field(default=None, max_length=64)


class UserMemoryPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: str
    user_id: int
    fact_type: str
    fact_text: str
    valid_from: datetime
    valid_to: datetime | None
    superseded_by: int | None
    source_session_id: str | None
    created_at: datetime


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    rate_limit_per_minute: int = Field(default=60, ge=1, le=6000)


class ApiKeyPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: str
    name: str
    key_prefix: str
    rate_limit_per_minute: int
    is_active: bool
    last_used_at: datetime | None
    created_at: datetime


class ApiKeyCreatedResponse(ApiKeyPublic):
    api_key: str


class ExternalConfigResponse(BaseModel):
    company_id: str
    company_name: str
    branding: dict[str, Any] = Field(default_factory=dict)
    behavior: dict[str, Any] = Field(default_factory=dict)
    agent_scope: dict[str, Any] = Field(default_factory=dict)


class WidgetBrandingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bot_name: str = Field(default="NexusIQ Assistant", min_length=1, max_length=80)
    primary_color: str = Field(default="#2563EB", pattern=r"^#[0-9a-fA-F]{6}$")
    theme: Literal["light", "dark", "auto"] = "light"
    position: Literal["right", "left"] = "right"
    launcher_icon: Literal["orb", "chat", "sparkle", "help"] = "orb"
    avatar_url: str = Field(default="", max_length=512)

    @field_validator("avatar_url")
    @classmethod
    def _validate_https_avatar(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if cleaned and not cleaned.lower().startswith("https://"):
            raise ValueError("avatar_url must use https:// (or be left blank).")
        return cleaned


class WidgetBehaviorConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    welcome_message: str = Field(
        default="Hi! How can I help you today?", min_length=1, max_length=500
    )
    starter_questions: list[str] = Field(default_factory=list, max_length=4)
    auto_open: bool = False

    @field_validator("starter_questions")
    @classmethod
    def _validate_starters(cls, items: list[str]) -> list[str]:
        return [s.strip()[:140] for s in items if s and s.strip()][:4]


class WidgetAgentScopeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed_routes: list[Literal["conversation", "documents", "database", "both"]] = Field(
        default_factory=lambda: ["conversation", "documents"],
        min_length=1,
        max_length=4,
    )


class WidgetConfigUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    branding: WidgetBrandingConfig = Field(default_factory=WidgetBrandingConfig)
    behavior: WidgetBehaviorConfig = Field(default_factory=WidgetBehaviorConfig)
    agent_scope: WidgetAgentScopeConfig | None = None


class ExternalChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    session_id: str | None = Field(default=None, max_length=64)
