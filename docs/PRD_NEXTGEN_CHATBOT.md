# Product Requirements Document (PRD)
## NexusIQ: Next-Gen Multi-Agent Enterprise RAG & SQL Intelligence Platform

---

## 1. Document Control & Executive Summary

| Field | Detail |
| :--- | :--- |
| **Product Name** | **NexusIQ** (Evolving from the **MinaIQ** Multi-Agent Enterprise Baseline) |
| **Document Version** | `2.0.0` (V1 Core Baseline + V2 Next-Gen Architecture) |
| **Status** | Approved for Implementation & Technical Evaluation |
| **Target Architecture** | Multi-Agent LangGraph Orchestrator, Hybrid RAG + DuckDB/SQL Engine, React SSE Client |
| **Deployment Model** | Multi-Tenant SaaS & Self-Hosted Private Cloud (Docker Compose / 100% Free Local Option) |

### 1.1 Vision & Problem Statement
Traditional enterprise chatbots rely on a single-vector Retrieval-Augmented Generation (RAG) loop that chunks documents into a vector store and passes top-$k$ snippets to an LLM. This design fails in real-world enterprises for four critical reasons:

1. **Inability to Perform Exact Math & Aggregations**: Vector similarity search cannot accurately execute `SUM`, `COUNT`, `AVG`, or multi-table `JOIN` operations across spreadsheets or live relational databases—causing severe numerical hallucinations.
2. **Siloed Unstructured vs. Structured Data**: Business questions frequently require reconciling unstructured policy documents or PDF invoices against structured SQL ERP records.
3. **Lack of Zero-Trust Guardrails**: Passing raw database credentials, unrestricted SQL permissions, or unredacted PII directly to an LLM exposes organizations to data leaks and destructive mutations (`DROP`, `UPDATE`, `DELETE`).
4. **Static, Non-Verifiable Responses**: Users receive plain text without exact page-level citations, generated SQL previews, interactive visual charts, or confidence verification.

### 1.2 Core Value Proposition
**NexusIQ** solves these challenges by providing a unified, multilingual, multi-tenant conversational intelligence platform powered by specialized AI agents coordinated through a stateful **LangGraph** orchestrator:
- **Unstructured Knowledge Agent**: Page-aware, OCR-capable Hybrid RAG with exact document/page citations.
- **Structured Data Agent**: AST-validated (`sqlglot`), read-only Text-to-SQL engine supporting both live enterprise databases (PostgreSQL, MySQL, MariaDB, Oracle, SQL Server) and uploaded spreadsheets (Excel/CSV compiled into Parquet and queried via embedded **DuckDB**).
- **Declarative API Agent**: Parameter-extracted invocation of admin-declared GET endpoints (zero fabricated URLs).
- **V2 Next-Gen Intelligence**: Cross-encoder reranking, Self-Healing SQL error loops, Corrective RAG (CRAG) hallucination checks, inline Generative UI charts, Human-in-the-Loop (HITL) action approvals, and automated PDF-to-SQL reconciliation.

### 1.3 Target Personas & User Roles

| Role / Persona | System Identifier | Primary Responsibilities & Access Scope |
| :--- | :--- | :--- |
| **Platform Super Admin** | `super_admin` | Platform operator; onboards client companies (`companies`), manages cross-tenant configuration, whitelists external domains (`company_websites`), and issues API keys (`api_keys`). |
| **Company Administrator** | `admin` | Tenant administrator; manages company users, connects/tests data sources, configures business aliases, views append-only audit logs (`audit_logs`), and manages documents. |
| **Operations / Analyst** | `member` | Day-to-day contributor; queries the assistant, uploads documents/spreadsheets, manages document status, and creates/tests data sources within their company. |
| **Business Consumer** | `viewer` | Read-only end user; interacts with chat and views personal session history; strictly isolated from internal schemas, credentials, document management, and audit logs. |
| **External Website User** | `external_widget` | Unauthenticated public or customer visitor interacting through an embeddable chat widget authenticated via a domain-locked `X-API-Key` (`POST /external/chat`). |

---

## 2. Product Scope & Phased Feature Matrix (V1 Baseline vs. V2 Next-Gen)

> [!NOTE]
> **V1 Baseline** represents the production foundation already verified in the MinaIQ codebase. **V2 Next-Gen** represents the advanced capabilities that elevate the platform beyond standard enterprise chatbots.

| Capability Area | V1 Baseline (Core Production Foundation) | V2 Next-Gen Enhancements (Competitive Edge) |
| :--- | :--- | :--- |
| **Orchestration** | LangGraph Supervisor (`documents`, `database`, `api`, `both`, `conversation`), contextual query rewriting, cross-agent fallback handoffs. | Plan-and-Solve multi-step decomposition, collapsible **Reasoning Traces**, and **Human-in-the-Loop (HITL)** approval interrupts. |
| **Document RAG** | PyMuPDF extraction + Gemini Vision / Tesseract OCR fallback, `document_pages` page-map registry, ChromaDB dense vectors, `anchor_detector` quote grounding. | **Hybrid Search** (Dense `bge-m3` + Sparse BM25 via Reciprocal Rank Fusion) + **Cross-Encoder Reranker** (`bge-reranker-large`) + **CRAG** verification. |
| **Structured Data & SQL** | Embedded **DuckDB** over cleaned Parquet sheets; SQLAlchemy read-only connectors; `sqlglot` AST allowlist enforcement; `rapidfuzz` value grounding; `source_aliases` glossary. | **Self-Healing SQL Loop** (feeds DB syntax/column errors back to LLM for up to 3 automatic rewrites) + **Sandboxed Python Code Interpreter**. |
| **API Integrations** | Admin-declared REST `GET` operations; model picks operation by name and extracts typed parameters. | **Model Context Protocol (MCP)** client support for plug-and-play Notion, Slack, GitHub, Google Drive, and Jira tools. |
| **Reconciliation & Memory** | In-session conversational history (`chat_memory.py`) with isolated SQL history guardrails; persisted `chat_messages` UI logs. | **Cross-Source Reconciliation Agent** (PDF invoices vs. ERP SQL diffing) + **Long-Term Episodic Memory** (user KPI definitions & preferences). |
| **UX & Visualization** | React 18 + Vite + TailwindCSS; SSE token streaming; Markdown + Mermaid rendering; clickable document previews and SQL result tables. | **Generative UI Widgets** (auto-rendered interactive Recharts/Chart.js bar, line, and pie charts) + **Bidirectional Voice-to-Voice** (WebRTC + Whisper/Kokoro). |
| **Security & Governance** | Argon2id password hashing, JWT + SHA-256 rotated `refresh_tokens`, Fernet `APP_ENCRYPTION_KEY` secret vault, append-only `audit_logs`, multi-tenant `company_id` isolation. | **Microsoft Presidio PII Masking** prior to external LLM calls + **Document Chunk Row-Level Security (RLS)** + **RAGAS Automated CI Evaluation**. |

---

## 3. User Stories & Functional Requirements (FR)

### FR-1: Multi-Agent Routing & Orchestration
- **FR-1.1 Intent Classification**: The Supervisor node shall evaluate every incoming query (plus optional recent turn context) and route it to `conversation`, `documents`, `database`, `api`, or `both`.
- **FR-1.2 Deterministic Signal Overrides**: High-confidence deterministic rules (e.g., greetings, explicit SQL/metric keywords when tables exist) shall short-circuit or guide the LLM router to minimize latency and token cost.
- **FR-1.3 Cross-Agent Fallback & Handoff**: If the initial specialist fails (`FailureKind.EMPTY_RESULT`, `LOW_CONFIDENCE`, or `NO_RELEVANT_CHUNKS`), the `handoff` engine shall dynamically route the state to an alternate eligible specialist before conceding.
- **FR-1.4 Multilingual Support**: The system shall automatically detect the user's input language (`language.py`) and instruct the Synthesizer node to respond in that exact language while preserving technical terms and SQL accuracy.

### FR-2: Document Ingestion, OCR & Page-Aware RAG
- **FR-2.1 Asynchronous Job Queue**: File uploads (`POST /documents/upload`) shall return HTTP `202 Accepted` immediately, persisting an `ingestion_jobs` row in PostgreSQL. Background workers claim jobs atomically using `SELECT ... FOR UPDATE SKIP LOCKED` with heartbeat monitoring to recover abandoned jobs.
- **FR-2.2 Hybrid PDF & Image Extraction**: `PyMuPDF` extracts native text layers per page; image-only or scanned pages automatically fall back to Gemini Vision OCR or local `pytesseract`.
- **FR-2.3 Page-Boundary Registry**: Extracted page text and rendered page thumbnails (`image_id`) shall be stored in `document_pages` so citations link to exact page numbers and visual previews rather than approximate chunk markers.
- **FR-2.4 Private vs. Shared Scoping**: Uploaders may mark documents `is_private=True`, restricting retrieval strictly to `uploaded_by_user_id` within `company_id`.
- **FR-2.5 (V2) Hybrid Reranking & CRAG**: Retrieval shall fuse Dense + BM25 scores via RRF, rerank the top 25 candidates via Cross-Encoder to top 6, and run a groundedness verifier prior to final synthesis.

### FR-3: Structured Data & Text-to-SQL
- **FR-3.1 Spreadsheet Auto-Pipeline**: Uploaded `.xlsx`, `.xls`, and `.csv` files shall be parsed by `tabular_loader.py`, automatically detecting header rows, stripping blank/summary totals, saving a cleaned Parquet file, and registering a sanitized `table_name` in `tabular_datasets`.
- **FR-3.2 External Read-Only Database Connectors**: Admins can connect PostgreSQL, MySQL, MariaDB, Oracle, or SQL Server databases (`POST /sources/database`), tested before saving (`POST /sources/{id}/test`).
- **FR-3.3 AST SQL Guardrails (`sql_safety.py`)**: Every LLM-generated SQL query shall be parsed with `sqlglot` to verify:
  1. Single statement only; strictly `SELECT` / `WITH` (CTE) — no DML/DDL (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`).
  2. Every referenced table exists in the tenant's verified allowlist.
  3. Automatic `LIMIT` injection to prevent memory exhaustion.
- **FR-3.4 Business Glossary & Value Grounding**: Admins can attach `source_aliases` (e.g., `users` $\rightarrow$ `"staff"`, `"active employees"`) and use `rapidfuzz` value grounding (`value_grounding.py`) to resolve user typos in filter literals.
- **FR-3.5 (V2) Self-Healing SQL Loop**: When a validated query fails at database execution (e.g., type mismatch or unknown column), the agent shall catch the engine error, inject the error + schema back into the SQL generator, and retry up to 3 times before falling back.

### FR-4: Declarative REST API Integration
- **FR-4.1 Admin-Declared Operations**: Admins register base URLs, auth headers, and named `GET` operation schemas (`POST /sources/api`).
- **FR-4.2 Safe Parameter Execution**: The `api_agent` selects an operation by name and fills declared query/path parameters—the LLM never constructs arbitrary URLs or executes `POST`/`DELETE` mutations without V2 HITL approval.

### FR-5: Real-Time Streaming UX & Generative UI
- **FR-5.1 SSE Event Protocol**: `POST /chat/stream` shall stream structured Server-Sent Events (`text/event-stream`):
  - `stage`: Real-time progress (`routing`, `searching_documents`, `querying_database`, `synthesizing`).
  - `token`: Incremental answer text chunks.
  - `metadata` / `done`: Final `citations`, generated `sql`, `database_rows`, `api_rows`, and `agents_used`.
  - *(V2)* `chart_spec`: Declarative JSON specification (Recharts/Vega-Lite) for automatic visualization of numeric SQL output.
  - *(V2)* `approval_request`: Paused LangGraph thread ID + proposed action payload for HITL user sign-off.

### FR-6: RBAC, Multi-Tenancy & Embeddable Widget
- **FR-6.1 Permission Enforcement Matrix**:

| Capability / Route Group | `viewer` | `member` | `admin` | `super_admin` |
| :--- | :---: | :---: | :---: | :---: |
| Chat, Streaming & Personal History (`chat`) | ✅ | ✅ | ✅ | ✅ |
| View Document Library & Queue (`view_documents`) | ❌ | ✅ | ✅ | ✅ |
| Upload, Reindex, Delete Docs (`manage_documents`) | ❌ | ✅ | ✅ | ✅ |
| Connect, Test, Alias Data Sources (`manage_sources`) | ❌ | ✅ | ✅ | ✅ |
| Manage Company Users (`manage_users`) | ❌ | ❌ | ✅ | ✅ |
| View Append-Only Audit Logs (`view_audit`) | ❌ | ❌ | ✅ | ✅ |
| Manage Whitelisted Websites & API Keys (`manage_websites`, `manage_api_keys`) | ❌ | ❌ | ✅ | ✅ |
| Onboard & Manage Client Companies (`manage_companies`) | ❌ | ❌ | ❌ | ✅ |

- **FR-6.2 Plug-and-Play External Chat Widget & White-Label Customization**:
  - **Zero-Build Embed (`<script>` Web Component)**: Any website can embed the assistant via a 1-line `<script>` tag rendering an isolated **Shadow DOM** `<nexusiq-widget>` (preventing CSS collisions), or via the `@nexusiq/react-widget` package.
  - **Domain-Locked Security**: External requests authenticate via `X-API-Key` verified against SHA-256 `api_keys.key_hash`, validated against `company_websites` origins, and throttled per `rate_limit_per_minute`.
  - **No-Code Remote Customization (`companies.config`)**: Admins customize branding (`bot_name`, colors, logo, position, custom CSS), `starter_prompts`, custom `persona_prompt`, `allowed_routes` (e.g., `documents` + `api`), and escalation webhooks dynamically via `PATCH /companies/{id}/widget-config` without code changes or redeployment.
  - **Developer Plugin Extensibility**: Developers can add custom data connectors (`@register_source_connector`), specialist agent nodes (`@register_agent_node`), and React UI slot overrides without editing the core orchestrator.

---

## 4. System Architecture & Data Flow Diagrams

### 4.1 End-to-End Multi-Agent Execution Pipeline (V1 + V2)

```mermaid
flowchart TD
    User(["User Query (Web UI / Widget / Voice)"]) --> Auth["Auth, RBAC & Tenant Guard\n(JWT / API Key + Rate Limit)"]
    Auth --> PII["V2: PII Masking & Memory Injection\n(Presidio + Episodic Memory)"]
    PII --> Rewrite["Contextual Query Rewriter\n& Language Detector"]
    Rewrite --> Router{"Supervisor / Router\n(LangGraph State Machine)"}

    Router -->|"conversation"| Conv["Direct Conversation Node"]
    Router -->|"documents"| DocAgent["Document Agent\n(Hybrid BM25 + Dense + Reranker)"]
    Router -->|"database"| SQLAgent["Structured Data Agent\n(Schema + Aliases + sqlglot AST)"]
    Router -->|"api"| APIAgent["API Agent\n(Declared GET Ops / V2 MCP Tools)"]
    Router -->|"both"| Parallel["Parallel Execution\n(Doc + SQL / V2 Reconciliation)"]

    SQLAgent -->|"DB Error"| SelfHeal{"V2: Self-Healing Retry\n(< 3 attempts?)"}
    SelfHeal -->|"Yes"| SQLAgent
    SelfHeal -->|"No"| Handoff["Handoff / Fallback Engine"]

    DocAgent -->|"Empty / Low Score"| Handoff
    Handoff -->|"Try Alternate Source"| Router

    DocAgent --> CRAG["V2: CRAG Groundedness Check\n& Citation Anchor Verification"]
    SQLAgent --> CodeViz["V2: Python Sandbox &\nAuto-Chart Spec Generator"]
    APIAgent --> HITL{"V2: Mutation / Action?\n(HITL Approval Gate)"}
    Parallel --> CRAG
    Conv --> Synth

    HITL -->|"Approved"| Synth["Synthesizer Node\n(Bilingual Grounded Answer)"]
    CRAG --> Synth
    CodeViz --> Synth

    Synth --> SSE(["SSE Stream to Client\n(stage, token, sql, citations, chart_spec)"])
```

### 4.2 Complex "BOTH" Query Sequence Lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor User as Enterprise Member
    participant UI as React Frontend (SSE)
    participant API as FastAPI (/chat/stream)
    participant Graph as LangGraph Orchestrator
    participant Doc as Document Agent (Chroma/Reranker)
    participant SQL as SQL Agent (sqlglot + DuckDB/PG)
    participant Synth as Synthesizer + CRAG

    User->>UI: "Compare vendor penalty clauses in PDF against Q3 late deliveries"
    UI->>API: POST /chat/stream (Bearer JWT)
    API->>API: Validate JWT, RBAC ("chat"), & tenant company_id
    API->>Graph: Invoke compiled graph with ChatState + on_token callback

    Graph-->>UI: SSE event: stage ("routing")
    Graph->>Graph: Supervisor selects route = "both"

    par Parallel Specialist Execution
        Graph-->>UI: SSE event: stage ("searching_documents")
        Graph->>Doc: Retrieve chunks scoped to company_id + user access
        Doc-->>Graph: Matched clauses + page_number anchors
    and
        Graph-->>UI: SSE event: stage ("querying_database")
        Graph->>SQL: Generate SQL -> sqlglot AST allowlist check -> Execute read-only
        SQL-->>Graph: Validated SQL string + Q3 late delivery rows
    end

    Graph-->>UI: SSE event: stage ("synthesizing")
    Graph->>Synth: Merge PDF clauses + SQL rows -> Verify groundedness
    loop Streaming Answer
        Synth-->>UI: SSE event: token ("Based on...")
    end
    Synth-->>UI: SSE event: done (citations, sql, database_rows, chart_spec)
    API->>API: Persist turn in app_meta.chat_messages
```

---

## 5. Database Architecture & Entity-Relationship Diagram (ERD)

### 5.1 The Two-Store Split Design
To prevent an LLM agent from ever reading or mutating application security tables, **NexusIQ** enforces a strict architectural separation across three storage engines:

1. **Control Plane (`app_meta` schema in PostgreSQL, managed via Alembic)**: Stores users, companies, encrypted credentials, document registries, job queues, audit logs, and chat history. The SQL Agent's engine **never** receives credentials with access to `app_meta`.
2. **Vector & Lexical Store (ChromaDB / Qdrant)**: Stores chunk embeddings and metadata (`company_id`, `doc_id`, `page_number`, `is_private`, `uploaded_by_user_id`). Synchronized via `doc_id` for atomic deletion.
3. **Analytical & Business Data Plane (DuckDB over Parquet + Read-Only External SQL)**: Executes analytical queries over uploaded spreadsheets (`tabular_datasets.parquet_path`) and read-only transactions against customer ERPs/databases.

### 5.2 Control Plane Entity-Relationship Diagram

```mermaid
erDiagram
    companies ||--o{ users : "employs"
    companies ||--o{ documents : "owns"
    companies ||--o{ data_sources : "connects"
    companies ||--o{ ingestion_jobs : "queues"
    companies ||--o{ chat_messages : "scopes"
    companies ||--o{ audit_logs : "records"
    companies ||--o{ company_websites : "whitelists"
    companies ||--o{ api_keys : "authenticates"

    users ||--o{ refresh_tokens : "holds"
    users ||--o{ chat_messages : "authors"

    documents ||--o{ document_pages : "maps pages"
    data_sources ||--|| source_credentials : "encrypts secret"
    data_sources ||--o{ tabular_datasets : "exposes sheets"
    data_sources ||--o{ source_aliases : "defines terms"

    companies {
        int id PK
        string company_id UK
        string name
        string status
        json config
    }
    users {
        int id PK
        string company_id
        string email UK
        string password_hash
        string role
        boolean is_active
    }
    documents {
        int id PK
        string company_id
        string doc_id UK
        string filename
        string status
        boolean is_private
        int uploaded_by_user_id
        string ocr_status
        int num_pages
    }
    document_pages {
        int id PK
        string doc_id
        int page_number
        string source_type
        text text
        string image_id
    }
    data_sources {
        int id PK
        string company_id
        string source_id UK
        string name
        string source_type
        string status
        json config
        json discovered_schema
    }
    source_credentials {
        int id PK
        string source_id UK
        string auth_type
        string scheme
        text secret
        string hint
    }
    tabular_datasets {
        int id PK
        string dataset_id UK
        string source_id
        string table_name UK
        string parquet_path
        int row_count
        json columns
    }
    ingestion_jobs {
        int id PK
        string company_id
        string job_id UK
        string status
        int progress_pct
        string locked_by
        datetime heartbeat_at
    }
    chat_messages {
        int id PK
        string company_id
        string session_id
        int user_id
        string role
        text content
        string route
        text sql
        json citations
    }
```

---

## 6. API Contract & Endpoint Specification

All authenticated endpoints require `Authorization: Bearer <access_token>` unless marked public. Multi-tenant isolation derives `company_id` strictly from the verified JWT or API Key—never from untrusted client body parameters (except `super_admin` cross-tenant management).

| Domain | Method & Endpoint | Permission Required | Description |
| :--- | :--- | :--- | :--- |
| **Auth** | `POST /auth/login` | Public | Verify Argon2id password, issue JWT access token + `httpOnly` refresh cookie. |
| **Auth** | `POST /auth/refresh` | Refresh Cookie | Rotate SHA-256 refresh token row; revoke replay attempts. |
| **Auth** | `POST /auth/logout` | Authenticated | Revoke active refresh token and clear cookie. |
| **Auth** | `GET /auth/me`, `PATCH /auth/me`, `POST /auth/change-password` | Authenticated | Profile retrieval, self-update, and credential rotation. |
| **Chat** | `POST /chat` | `chat` | Synchronous multi-agent execution returning full JSON answer, SQL, and citations. |
| **Chat** | `POST /chat/stream` | `chat` | SSE stream emitting `stage`, `token`, `citations`, `sql`, and (V2) `chart_spec` events. |
| **Chat** | `POST /chat/documents`, `POST /chat/database` | `chat` | Direct specialist bypass endpoints for targeted testing or focused UI modes. |
| **Chat** | `GET /chat/sessions`, `GET /chat/sessions/{id}`, `DELETE /chat/sessions/{id}` | `chat` | List, inspect, or delete personal conversation sessions. |
| **External** | `GET /external/config` *(V2)* | `X-API-Key` + Origin | Fetch public tenant widget branding, starter prompts, and enabled feature flags. |
| **External** | `POST /external/chat`, `POST /external/chat/stream` *(V2)* | `X-API-Key` + Origin | Rate-limited public widget endpoints (sync & SSE) scoped to tenant `company_id` and `allowed_routes`. |
| **Documents** | `POST /documents/upload` | `manage_documents` | Queue PDF, DOCX, TXT, MD, CSV, or XLSX upload (`202 Accepted` + `job_id`). |
| **Documents** | `GET /documents`, `GET /documents/{id}/preview`, `GET /documents/{id}/download` | `view_documents` | Paginated library listing, inline preview, and original file download. |
| **Documents** | `POST /documents/{id}/reindex`, `PATCH /documents/{id}/status`, `DELETE /documents/{id}` | `manage_documents` | Enable/disable doc visibility, re-run OCR/embeddings, or purge from DB + Vector Store. |
| **Documents** | `GET /documents/jobs`, `GET /documents/jobs/{id}`, `POST /documents/jobs/{id}/retry`, `DELETE /documents/jobs/{id}` | `view_documents` / `manage_documents` | Monitor live `progress_pct` / `progress_note`, retry failed jobs, or cancel queued jobs. |
| **Documents** | `GET /documents/page-image/{image_id}` | `view_documents` | Serve rendered PDF page image for visual citation inspection. |
| **Sources** | `GET /sources`, `POST /sources/database`, `POST /sources/api`, `POST /sources/import-env` | `manage_sources` | Register encrypted SQL DBs or declared REST APIs; migrate legacy `.env` DBs. |
| **Sources** | `POST /sources/{id}/test`, `PATCH /sources/{id}/status`, `DELETE /sources/{id}` | `manage_sources` | Verify connectivity/discover schema, toggle active state, or purge source + Parquet data. |
| **Sources** | `GET /sources/{id}/aliases`, `POST /sources/{id}/aliases`, `DELETE /sources/{id}/aliases/{alias_id}` | `manage_sources` | Manage business glossary synonyms and descriptions mapped to tables/operations. |
| **Admin** | `GET /users`, `POST /users`, `PATCH /users/{id}`, `DELETE /users/{id}` | `manage_users` | Company-scoped user lifecycle and role assignment. |
| **Admin** | `GET /audit` | `view_audit` | Paginated inspection of append-only security and operational audit trails. |
| **Platform** | `GET /companies`, `POST /companies`, `GET /companies/{id}`, `PATCH /companies/{id}` | `manage_companies` (`super_admin`) | Multi-tenant onboarding and company status/branding management. |
| **Platform** | `PATCH /companies/{id}/widget-config` *(V2)* | `manage_websites` / `admin` | Live no-code customization of widget theme, persona prompt, starter chips, and agent scope. |
| **Platform** | `GET/POST/DELETE /companies/{id}/api-keys`, `GET/POST/DELETE /companies/{id}/websites` | `manage_api_keys` / `manage_websites` | Issue/revoke SHA-256 external API keys and manage CORS domain allowlists. |
| **System** | `GET /health`, `GET /metrics` | Public / Ops | Liveness/readiness probes (Postgres, ChromaDB, worker status) and Prometheus metrics. |

---

## 7. Non-Functional Requirements (NFRs), Security & Guardrails

### 7.1 Performance SLAs
- **Time-to-First-Token (TTFT)**: `< 1.5 seconds` on streaming chat responses (excluding cold local LLM loads).
- **Upload Request Latency**: `< 500 ms` (`POST /documents/upload` offloads heavy OCR/embedding work to the async Postgres job worker).
- **Analytical SQL Execution**: `< 500 ms` for DuckDB Parquet scans up to 1M rows; strict `10s` statement timeout on external SQL connectors.
- **Vector + Rerank Latency**: `< 300 ms` combined hybrid retrieval and reranking per query.

### 7.2 Security & Privacy Architecture

> [!CAUTION]
> **Zero-Trust Credential & SQL Execution Rules**
> 1. **Fernet Encryption at Rest**: All database passwords and API bearer tokens in `source_credentials` are encrypted using `APP_ENCRYPTION_KEY` (Fernet AES-128-CBC + HMAC-SHA256) and decrypted only inside the ephemeral query execution context. Secrets are never returned in API responses or injected into LLM prompts.
> 2. **Strict SQL Sandboxing**: `sqlglot` AST validation rejects multi-statements, writes, system catalog probes, and unlisted tables before any SQL string reaches a database driver.
> 3. **HTTP Security Headers**: Every API response enforces `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and strict explicit CORS origins.
> 4. **V2 PII Scrubbing**: Sensitive patterns (SSN, PAN, Credit Cards, Emails) are anonymized via Microsoft Presidio before leaving the enterprise boundary to third-party LLM APIs.

### 7.3 Reliability & Observability
- **Worker Fault Tolerance**: Ingestion jobs track `locked_by` and `heartbeat_at`. Crashed workers leave stale heartbeats that are automatically detected and re-queued without losing files.
- **Structured Observability**: JSON-formatted application logs with correlation `request_id`, Prometheus `/metrics` endpoint, and **Langfuse** distributed tracing capturing per-node LangGraph latency, token usage, and cost.

---

## 8. Evaluation Framework, KPIs & Success Metrics

An enterprise AI system must be measured quantitatively before deployment and in continuous CI pipelines:

| Evaluation Dimension | Metric / Framework | Target Benchmark | Measurement Method |
| :--- | :--- | :--- | :--- |
| **RAG Context Precision** | RAGAS Context Precision@6 | `>= 0.85` | Automated golden Q&A dataset run via CI |
| **Answer Faithfulness** | RAGAS Faithfulness (Anti-Hallucination) | `>= 0.95` | LLM-as-a-Judge verifying every claim against retrieved chunks/rows |
| **SQL Valid AST Rate** | Syntactically valid & allowlist-compliant % | `>= 99%` | `sqlglot` validator telemetry across test suite |
| **SQL Execution Accuracy** | Correct answer match vs. human SQL | `>= 90%` (with V2 Self-Heal) | Golden Text-to-SQL benchmark suite |
| **Router Accuracy** | Supervisor precision across 5 routes | `>= 95%` | Confusion matrix on labeled enterprise intent dataset |
| **Operational Reliability** | Ingestion job completion rate | `>= 99.5%` | `ingestion_jobs` success vs. permanent failure ratio |

---

## 9. Implementation Milestones & Tutor Sprint Plan

This phased sprint plan doubles as both a **delivery roadmap** and an **interview-ready engineering curriculum**:

| Sprint | Focus Area | Concrete Deliverables & Verification Gate |
| :--- | :--- | :--- |
| **Sprint 1** | **Control Plane & Auth Skeleton** | FastAPI app, PostgreSQL `app_meta` schema via Alembic, Argon2id + JWT + RBAC (`require_permission`), `/health` check. |
| **Sprint 2** | **Async Ingestion & Page-Aware RAG** | `ingestion_jobs` worker (`SKIP LOCKED`), PyMuPDF + Tesseract/Vision OCR, `document_pages` map, ChromaDB semantic retrieval. |
| **Sprint 3** | **Structured Data & Safe Text-to-SQL** | Excel/CSV-to-Parquet pipeline (`tabular_loader`), DuckDB execution, read-only SQLAlchemy connector, `sqlglot` AST guardrails + `source_aliases`. |
| **Sprint 4** | **LangGraph Multi-Agent Brain** | `ChatState`, Supervisor router, Document/Database/API nodes, `handoff` fallback engine, bilingual Synthesizer. |
| **Sprint 5** | **Streaming UX & Multi-Tenant Widget** | SSE `/chat/stream` UI, citation page previews, SQL result tables, `companies` + `api_keys` external widget endpoint. |
| **Sprint 6** | **V2 Intelligence Upgrades** | Hybrid BM25+Dense+Reranker, Self-Healing SQL retry loop, CRAG groundedness check, inline Recharts Generative UI charts. |
| **Sprint 7** | **Enterprise Hardening & Evals** | Langfuse tracing, Presidio PII masking, HITL approval gate, RAGAS automated evaluation suite, Docker Compose production deployment. |
