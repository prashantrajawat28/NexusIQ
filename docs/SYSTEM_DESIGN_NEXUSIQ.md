# System Design Specification: NexusIQ
## End-to-End Architecture for a Next-Gen Multi-Agent Enterprise RAG & SQL Platform

---

## 1. System Design Overview & Architectural Principles

**NexusIQ** is engineered as a zero-trust, multi-tenant, multi-agent conversational platform that unifies unstructured documents, structured relational databases, spreadsheets, and live external tools behind one real-time streaming interface.

### Core Design Tenets

1. **Three-Store Isolation**:
   - **Control Plane (`app_meta` in PostgreSQL)**: Users, companies, encrypted credentials, ingestion queues, audit logs, chat history, and semantic memories.
   - **Hybrid Vector & Lexical Store (ChromaDB/Qdrant + BM25 Index)**: Document chunk embeddings, sparse lexical indexes, and tenant/privacy metadata.
   - **Federated Analytical Data Plane (DuckDB + Read-Only External SQL)**: Cleaned Parquet datasets for spreadsheets and strictly read-only SQLAlchemy connections to external customer databases. The SQL Agent never receives credentials to `app_meta`.
2. **Deterministic Guardrails Around Probabilistic LLMs**:
   - LLMs never execute raw SQL unchecked—`sqlglot` AST parsing, table allowlists, `join_safety` cardinality guards, and `rapidfuzz` value grounding act as deterministic gates.
   - LLMs never invent REST URLs—only admin-declared GET operations or verified MCP tool schemas are callable.
3. **Zero-Blocking Asynchronous I/O**:
   - Chat responses stream over **Server-Sent Events (SSE)** with granular stage, reasoning, token, SQL, citation, and chart payloads.
   - Heavy file parsing, OCR, and embedding generation run out-of-band in a Postgres-backed job queue (`SELECT ... FOR UPDATE SKIP LOCKED`) with worker heartbeats.
4. **Compute & Model Agnosticism**:
   - Every LLM, embedding model, reranker, and OCR engine sits behind an adapter interface so the entire platform runs **100% free and offline** (Ollama + `sentence-transformers` + `bge-reranker` + Tesseract + ChromaDB + DuckDB) or scales seamlessly to cloud frontier models.

---

## 2. High-Level System Architecture (HLA)

The platform is organized into six decoupled architectural tiers:

```mermaid
flowchart TB
    subgraph T1["Tier 1: Multi-Channel Client Layer"]
        WebApp["React 18 + Vite Web App\n(Chat, Dynamic Charts, Reasoning Drawer, Admin)"]
        Widget["Embeddable JS Widget\n(Domain-Locked External Chat)"]
        VoiceUI["WebRTC Voice Interface\n(Whisper STT + Kokoro TTS)"]
    end

    subgraph T2["Tier 2: API Gateway & Zero-Trust Security Edge"]
        Gateway["FastAPI Middleware\n(Security Headers, CORS, Request ID)"]
        AuthEdge["Auth & Tenant Guard\n(JWT + SHA-256 Refresh / X-API-Key + Rate Limit)"]
        Presidio["Inline PII Anonymizer\n(Microsoft Presidio Scrub & Restore)"]
    end

    subgraph T3["Tier 3: LangGraph Cognitive Orchestration Engine"]
        MemRewriter["Episodic Memory Injector\n& Contextual Query Rewriter"]
        Supervisor{"Hybrid Supervisor Router\n(Deterministic Signals + LLM)"}
        Handoff["Handoff & Fallback Controller"]
        CRAG["CRAG Groundedness Verifier\n& Citation Anchor Checker"]
        Synth["Bilingual Synthesizer\n(SSE Token & Metadata Streamer)"]
    end

    subgraph T4["Tier 4: Specialist Execution Engines"]
        DocEngine["Hybrid RAG Engine\n(Anchor Fast-Path + BM25/Dense RRF + Reranker)"]
        SQLEngine["Federated Text-to-SQL Engine\n(DuckDB + sqlglot AST + Self-Heal + Auto-Chart)"]
        ReconEngine["Cross-Source Reconciliation Engine\n(PDF Extractions vs. ERP SQL Diff)"]
        ToolEngine["Declarative API & MCP Runner\n(Read Ops + HITL Write Gate)"]
    end

    subgraph T5["Tier 5: Three-Plane Storage Layer"]
        PGMeta[("PostgreSQL Control Plane\napp_meta + Fernet Vault + HITL State")]
        VecStore[("Vector & Lexical Store\nChromaDB / Qdrant + BM25 Index")]
        DataPlane[("Analytical Data Plane\nDuckDB Parquet + Read-Only ERP SQL")]
    end

    subgraph T6["Tier 6: Async Worker & Observability Layer"]
        Worker["Ingestion Worker Pool\n(SKIP LOCKED + PyMuPDF/OCR + Tabular Cleaner)"]
        Obs["Observability & Evals\n(Langfuse Traces + Prometheus + RAGAS CI)"]
    end

    WebApp --> Gateway
    Widget --> Gateway
    VoiceUI --> Gateway
    Gateway --> AuthEdge --> Presidio --> MemRewriter --> Supervisor

    Supervisor -->|"documents"| DocEngine
    Supervisor -->|"database"| SQLEngine
    Supervisor -->|"both"| ReconEngine
    Supervisor -->|"api / mcp"| ToolEngine

    DocEngine -->|"Miss"| Handoff
    SQLEngine -->|"Miss"| Handoff
    Handoff --> Supervisor

    DocEngine --> CRAG
    SQLEngine --> CRAG
    ReconEngine --> CRAG
    ToolEngine --> CRAG
    CRAG --> Synth --> Gateway

    DocEngine <--> VecStore
    SQLEngine <--> DataPlane
    ReconEngine <--> DataPlane
    MemRewriter <--> PGMeta
    AuthEdge <--> PGMeta
    Worker <--> PGMeta
    Worker --> VecStore
    Worker --> DataPlane
    Supervisor -.-> Obs
```

---

## 3. Low-Level Design (LLD) — Subsystem by Subsystem

### 3.1 LangGraph State Machine & `NexusChatState` Schema

Every conversation turn flows through a single typed state object (`NexusChatState`) passed across LangGraph nodes. Keeping callbacks (`on_event`) and telemetry inside explicit state rather than thread-local `ContextVar` ensures concurrency safety across FastAPI threadpools and parallel LangGraph branches.

```python
from typing import Any, Callable, Dict, List, Literal, Optional, TypedDict

Route = Literal["documents", "database", "api", "both", "conversation"]

class ReasoningStep(TypedDict):
    node: str
    summary: str
    duration_ms: float
    metadata: Dict[str, Any]

class NexusChatState(TypedDict, total=False):
    # --- Identity & Scoping ---
    company_id: str
    user_id: Optional[int]
    session_id: str

    # --- Input & Privacy ---
    question: str
    anonymized_question: str
    pii_map: Dict[str, str]
    rewritten_question: Optional[str]
    episodic_facts: List[str]
    language: str

    # --- Routing & Telemetry ---
    initial_route: Route
    signal_route: Optional[Route]
    reasoning_trace: List[ReasoningStep]

    # --- Specialist Inputs & Outputs ---
    document_question: str
    database_question: str
    api_question: str
    document_result: Dict[str, Any]
    database_result: Dict[str, Any]
    api_result: Dict[str, Any]
    reconciliation_result: Dict[str, Any]

    # --- V2 Self-Healing, CRAG & HITL ---
    sql_retry_count: int
    sql_error_history: List[str]
    crag_verdict: Dict[str, Any]
    hitl_pending_action: Optional[Dict[str, Any]]
    chart_spec: Optional[Dict[str, Any]]

    # --- Final Output & Streaming ---
    answer: str
    citations: List[Dict[str, Any]]
    sql: Optional[str]
    database_rows: List[Dict[str, Any]]
    api_request: Optional[str]
    api_rows: List[Dict[str, Any]]
    agents_used: List[str]
    on_event: Optional[Callable[[str, Dict[str, Any]], None]]
```

#### LangGraph Transition State Machine

```mermaid
stateDiagram-v2
    [*] --> PrivacyAndMemory: Receive Request
    PrivacyAndMemory --> QueryRewriter: PII Masked + Facts Loaded
    QueryRewriter --> SupervisorRouter: Rewritten Query + Language

    SupervisorRouter --> ConversationNode: route == "conversation"
    SupervisorRouter --> DocumentAgent: route == "documents"
    SupervisorRouter --> DatabaseAgent: route == "database"
    SupervisorRouter --> ApiMcpAgent: route == "api"
    SupervisorRouter --> ReconciliationParallel: route == "both"

    state DatabaseAgent {
        [*] --> SchemaPrune
        SchemaPrune --> GenerateSQL
        GenerateSQL --> GuardrailAST: sqlglot + join_safety + grounding
        GuardrailAST --> ExecuteQuery: AST Valid
        GuardrailAST --> SelfHealSQL: AST Error
        ExecuteQuery --> AutoChartAnalyzer: Success
        ExecuteQuery --> SelfHealSQL: DB Engine Error
        SelfHealSQL --> GenerateSQL: retry_count < 3
        SelfHealSQL --> [*]: max retries reached
        AutoChartAnalyzer --> [*]
    }

    state ApiMcpAgent {
        [*] --> SelectOperation
        SelectOperation --> CheckMutation
        CheckMutation --> HITLInterrupt: Write / Mutation Op
        CheckMutation --> ExecuteReadTool: Safe Read Op
        HITLInterrupt --> ExecuteWriteTool: User Approved
        HITLInterrupt --> [*]: User Rejected
    }

    DocumentAgent --> HandoffCheck: Low confidence / Empty
    DatabaseAgent --> HandoffCheck: NO_MATCH / Error
    HandoffCheck --> DocumentAgent: Fallback to Docs
    HandoffCheck --> DatabaseAgent: Fallback to SQL
    HandoffCheck --> CRAGVerifier: Terminal or Exhausted

    DocumentAgent --> CRAGVerifier: Chunks Found
    ReconciliationParallel --> CRAGVerifier: Diff Computed
    ApiMcpAgent --> CRAGVerifier: Tool Output
    ConversationNode --> Synthesizer

    CRAGVerifier --> Synthesizer: Groundedness Verified
    Synthesizer --> [*]: Stream SSE & De-anonymize PII
```

---

### 3.2 Hybrid Document RAG + Cross-Encoder Reranking + CRAG Pipeline

Pure dense vector search fails on exact alphanumeric identifiers (SKUs, invoice IDs, legal clause numbers like `4.2.1`). NexusIQ runs a **two-path hybrid pipeline** backed by exact page boundaries in `document_pages`.

```mermaid
flowchart LR
    subgraph Ingest["Offline Async Ingestion Pipeline"]
        Up["Upload File"] --> Q["Postgres ingestion_jobs\n(SKIP LOCKED)"]
        Q --> Ext["PyMuPDF Native Text\n+ Vision/Tesseract OCR"]
        Ext --> Pages["document_pages Table\n(Page Text + Image ID)"]
        Pages --> Chunk["Structure-Aware Chunker\n(600 tokens, 100 overlap)"]
        Chunk --> DenseW["Dense Embeddings\n(BAAI/bge-m3 -> Chroma/Qdrant)"]
        Chunk --> SparseW["Sparse Lexical Index\n(BM25 Tokens -> Index)"]
    end

    subgraph Query["Online Hybrid Retrieval Path"]
        UQuery["Query"] --> Anchor{"Anchor / Page\nDetector?"}
        Anchor -->|"Exact Page / Quote"| DetLookup["Deterministic Page Lookup\n(document_pages)"]
        Anchor -->|"Semantic / General"| ParSearch
        DetLookup -->|"Miss"| ParSearch

        subgraph ParSearch["Parallel Retrieval"]
            DTop["Dense Vector Search\n(Top 25)"]
            STop["BM25 Lexical Search\n(Top 25)"]
        end

        DTop --> RRF["Reciprocal Rank Fusion\n(k = 60)"]
        STop --> RRF
        RRF --> Rerank["Cross-Encoder Reranker\n(BAAI/bge-reranker-large -> Top 6)"]
        Rerank --> CRAGGate["CRAG Answerability &\nFaithfulness Gate"]
    end
```

#### Scoring Formula (Reciprocal Rank Fusion)
For every candidate chunk $d$ retrieved by Dense Vector search ($r_{\text{dense}}(d)$) and BM25 lexical search ($r_{\text{bm25}}(d)$):

$$RRF(d) = \frac{1}{60 + r_{\text{dense}}(d)} + \frac{1}{60 + r_{\text{bm25}}(d)}$$

- **Tenant & Privacy Isolation**: Every retrieval query injects a mandatory metadata filter:
  `company_id == current_company` AND (`is_private == False` OR `uploaded_by_user_id == current_user_id`).
- **CRAG Gate**: Before streaming begins, a fast binary evidence check verifies that the top-6 reranked passages explicitly support the answer. If not, control passes to the `handoff` engine to test structured sources before answering.

---

### 3.3 Federated Text-to-SQL, Self-Healing Loop & Auto-Visualization Engine

```mermaid
flowchart TD
    Q["Natural Language Question"] --> Prune["Schema Catalog & Source Aliases\n(Prune irrelevant tables)"]
    Prune --> Gen["LLM SQL Generator\n(Target Dialect + Value Catalog)"]
    Gen --> Gate1["Gate 1: sqlglot AST Parser\n(Single SELECT/WITH only, no DDL/DML)"]
    Gate1 --> Gate2["Gate 2: Table Allowlist\n(Strict company_id source scope)"]
    Gate2 --> Gate3["Gate 3: Join Safety Check\n(Cardinality & key collision guard)"]
    Gate3 --> Gate4["Gate 4: On-Demand Value Grounding\n(rapidfuzz literal alignment)"]
    Gate4 --> Gate5["Gate 5: Tie-Aware Row Limit\n(Re-validate AST + LIMIT N)"]

    Gate5 --> Exec{"Execute on Target Engine\n(DuckDB Federated / Read-Only SQL)"}
    Exec -->|"Success"| Chart["Auto-Chart Spec Analyzer\n(Detect time/category + numeric metrics)"]
    Exec -->|"SQL/AST Error"| Retry{"sql_retry_count < 3?"}
    Retry -->|"Yes"| Heal["Self-Healing Prompt\n(Inject DB error + exact column types)"]
    Heal --> Gen
    Retry -->|"No"| Fail["Return Structured Miss / Handoff"]

    Chart --> Out["Emit sql + database_rows + chart_spec"]
```

#### Key Engineering Improvements Over V1
1. **Federated DuckDB Execution**: Uploaded CSV/Excel files are cleaned (`tabular_loader.py`), stored as Parquet, and registered inside DuckDB. Using DuckDB's `postgres_scanner` / `mysql_scanner` (or ephemeral table staging), NexusIQ can join a spreadsheet target sheet with a live read-only ERP table when authorized—eliminating V1's `CrossSourceQuery` hard refusal.
2. **Self-Healing Reflexion Loop**: If DuckDB or PostgreSQL raises an execution error (e.g., `Binder Error: Referenced column "rev" not found` or date-casting mismatch), the loop feeds the exact exception and `information_schema` column types back to the LLM for up to 3 automatic corrections.
3. **Auto-Chart Spec Analyzer (`chart_generator.py`)**: Inspects the returned rows and column types deterministically:
   - `1 date/time column + >=1 numeric column` $\rightarrow$ `line` or `area` chart.
   - `1 categorical column (<= 12 rows) + 1 numeric column` $\rightarrow$ `bar` or `pie` chart.
   - Emits a lightweight JSON `chart_spec` over SSE so the React UI renders an interactive Recharts graph immediately above the raw table.

---

### 3.4 Cross-Source Reconciliation Engine (`both` Route)

When a user asks a reconciliation question (e.g., *"Check all uploaded Q3 vendor PDF invoices against our `purchase_orders` SQL table and flag discrepancies"*):
1. **Document Extraction Sub-Step**: The Document Agent retrieves all matching invoice pages and uses structured JSON extraction (Pydantic schema) to normalize fields (`vendor_name`, `invoice_id`, `po_number`, `billed_amount`, `due_date`).
2. **Ephemeral Staging**: Extracted JSON rows are loaded into an isolated, in-memory DuckDB table (`temp_doc_extractions`).
3. **SQL Diff Execution**: The SQL Agent runs a deterministic `LEFT JOIN` / `FULL OUTER JOIN` between `temp_doc_extractions` and `purchase_orders`, computing `amount_variance = billed_amount - po_amount` and status mismatches with zero LLM arithmetic hallucinations.

---

### 3.5 Human-in-the-Loop (HITL) & MCP Tool Execution

```mermaid
sequenceDiagram
    autonumber
    actor User as Authorized User
    participant UI as React Chat UI
    participant API as FastAPI Backend
    participant Graph as LangGraph Checkpointer
    participant MCP as External MCP / Write API

    User->>UI: "Create a Jira bug for the Q3 billing discrepancy"
    UI->>API: POST /chat/stream
    API->>Graph: Execute ApiMcpAgent
    Graph->>Graph: Detect mutation tool ("jira_create_issue")
    Graph->>API: Save checkpoint in hitl_approvals (status="pending")
    API-->>UI: SSE event: approval_request (action_id, tool, params)
    UI-->>User: Render Interactive Approval Card ([Approve] [Edit] [Reject])

    User->>UI: Clicks [Approve]
    UI->>API: POST /chat/approve (action_id, decision="approved")
    API->>Graph: Resume thread from checkpoint
    Graph->>MCP: Execute jira_create_issue(params)
    MCP-->>Graph: Issue KEY-402 Created
    Graph-->>UI: SSE stream confirmation & audit receipt
```

---

### 3.6 Safe Episodic Memory & Inline PII Vault

- **Why Raw Chat History Was Avoided for SQL in V1**: Feeding prior turns directly into a SQL generator risks leaking stale `WHERE` clauses from earlier questions into new queries.
- **V2 Solution (`memory_store.py`)**: A background post-turn extractor distills only **explicit, reusable business definitions and user preferences** (e.g., `"User defines 'Net ARR' as gross_arr - churn_discount"`, `"User's default region is APAC"`) into `user_memories`. These distilled facts are injected into a dedicated `[USER_PREFERENCES]` prompt block—never raw previous SQL strings.
- **Inline PII Vault (`pii_guard.py`)**: Before any prompt leaves the server to an external LLM provider, Microsoft Presidio scans for `EMAIL_ADDRESS`, `PHONE_NUMBER`, `CREDIT_CARD`, `US_SSN`, and `IBAN_CODE`, replacing them with deterministic placeholders (`<EMAIL_1>`) in `state["pii_map"]`. The Synthesizer restores authorized tokens only in the final local SSE output stream.

---

## 4. Database Schema & Storage Specification

### Control Plane (`app_meta` Schema in PostgreSQL via Alembic)

| Table Group | Table Name | Purpose & Key Columns |
| :--- | :--- | :--- |
| **Multi-Tenancy & External** | `companies` | Root tenant registry (`company_id`, `name`, `status`, `config`). |
| | `company_websites` | CORS & origin allowlist per tenant (`company_id`, `domain`, `is_active`). |
| | `api_keys` | SHA-256 hashed widget keys (`key_prefix`, `key_hash`, `rate_limit_per_minute`). |
| **Auth & RBAC** | `users` | Tenant-scoped accounts (`company_id`, `email`, `password_hash` Argon2id, `role`). |
| | `refresh_tokens` | Rotated SHA-256 refresh sessions (`user_id`, `token_hash`, `expires_at`, `revoked_at`). |
| **Documents & RAG** | `documents` | Master file registry (`doc_id`, `company_id`, `status`, `is_private`, `ocr_status`, `num_pages`). |
| | `document_pages` | Exact page boundaries & OCR text (`doc_id`, `page_number`, `text`, `image_id`). |
| | `document_bm25_index` *(V2)* | Serialized sparse lexical term frequencies scoped by `company_id` & `doc_id`. |
| | `ingestion_jobs` | Postgres queue (`job_id`, `status`, `progress_pct`, `locked_by`, `heartbeat_at`). |
| **Sources & SQL** | `data_sources` | External DBs, REST APIs, and spreadsheets (`source_id`, `source_type`, `discovered_schema`). |
| | `source_credentials` | Fernet-encrypted JSON secrets (`source_id`, `scheme`, `secret`, `hint`). |
| | `tabular_datasets` | Cleaned Parquet sheet registry (`dataset_id`, `table_name`, `parquet_path`, `columns`). |
| | `source_aliases` | Business glossary synonyms (`source_id`, `table_or_operation`, `alias`, `description`). |
| **V2 Agentic & Audit** | `chat_messages` | Persisted UI history (`session_id`, `role`, `content`, `route`, `sql`, `citations`). |
| | `user_memories` *(V2)* | Scoped semantic user preferences (`user_id`, `company_id`, `fact_type`, `fact_text`). |
| | `hitl_approvals` *(V2)* | LangGraph interrupt checkpoints (`action_id`, `thread_id`, `tool_name`, `payload`, `status`). |
| | `eval_runs` *(V2)* | Automated RAGAS & SQL benchmark metrics (`run_id`, `faithfulness`, `sql_accuracy`). |
| | `audit_logs` | Append-only immutable trail (`company_id`, `actor_email`, `action`, `resource_id`, `ip`). |

---

## 5. Real-Time SSE Wire Protocol & Frontend Architecture

### 5.1 `POST /chat/stream` SSE Event Specification

Every chunk emitted on `text/event-stream` follows the standard `event: <name>\ndata: <json>\n\n` format:

| Event Name | Payload Example | Frontend Behavior |
| :--- | :--- | :--- |
| `stage` | `{"stage": "searching_documents", "detail": "Reranking 25 candidates..."}` | Updates live status pill above the message bubble. |
| `reasoning` *(V2)* | `{"node": "database_agent", "summary": "Fixed missing group-by column on retry 1", "duration_ms": 420}` | Appends step to collapsible **Thinking Trace** drawer. |
| `token` | `{"text": "Total Q3 revenue "}` | Appends token incrementally to Markdown stream renderer. |
| `sql` | `{"query": "SELECT region, SUM(amount) ...", "rows": [...], "row_count": 4}` | Renders collapsible SQL inspector & interactive data table. |
| `chart_spec` *(V2)* | `{"type": "bar", "xKey": "region", "yKeys": ["total_revenue"], "data": [...]}` | Renders live Recharts visualization card inline. |
| `citations` | `{"items": [{"doc_id": "a1b2", "filename": "policy.pdf", "page": 4, "image_id": "..."}]}` | Renders clickable source chips linking to `CitationPageModal`. |
| `approval_request` *(V2)* | `{"action_id": "act_99", "tool": "jira_create_issue", "params": {"summary": "..."}}` | Renders interactive `[Approve & Execute]` / `[Reject]` card. |
| `done` | `{"session_id": "sess_123", "agents_used": ["database"], "crag_score": 0.98}` | Finalizes stream, saves turn, enables follow-up input. |

### 5.2 Frontend React 18 Component Hierarchy

```text
App.jsx
├── AuthProvider (JWT memory store + silent cookie refresh)
├── AppLayout.jsx
│   ├── Sidebar (ChatHistory, Navigation, Tenant Badge)
│   ├── ChatWorkspace.jsx
│   │   ├── MessageStream
│   │   │   ├── StageIndicatorPill
│   │   │   ├── ReasoningDrawer.jsx        (V2: Collapsible agent trace)
│   │   │   ├── MarkdownRenderer.jsx       (Code blocks + Mermaid diagrams)
│   │   │   ├── DynamicChartCanvas.jsx     (V2: Recharts auto-visualizer)
│   │   │   ├── SqlInspectorTable.jsx      (Sortable rows + CSV export)
│   │   │   ├── ApprovalCard.jsx           (V2: HITL action confirmation)
│   │   │   └── CitationChips + PageModal  (Visual page-image preview)
│   │   └── Composer (Text + File quick-attach + Voice mic toggle)
│   ├── DocumentLibrary.jsx + IngestionQueueDrawer
│   ├── IntegrationsAdmin.jsx (DB Connectors, REST APIs, MCP Servers, Aliases)
│   ├── UsersAdmin.jsx & AuditAdmin.jsx
│   └── CompaniesAdmin.jsx (Super Admin multi-tenant portal)
```

---

## 6. Complete Repository Directory Blueprint

The structure below preserves the existing **V1 MinaIQ** layout and shows exact module placement for all **V2 NexusIQ** upgrades:

```text
nexusiq/
├── docker-compose.yml                # Dev: Postgres, Chroma/Qdrant, Ollama, Langfuse
├── docker-compose.prod.yml           # Prod: Nginx, API replicas, Worker pool, PG
├── backend/
│   ├── alembic/                      # Versioned app_meta migrations
│   └── app/
│       ├── main.py                   # FastAPI entrypoint, security headers, lifespan
│       ├── worker.py                 # Standalone SKIP LOCKED ingestion process
│       ├── core/
│       │   ├── config.py             # Pydantic settings (LLM_PROVIDER, encryption, limits)
│       │   ├── crypto.py             # Fernet APP_ENCRYPTION_KEY vault helpers
│       │   ├── permissions.py        # 4-role RBAC dependency guards
│       │   ├── security.py           # Argon2id + JWT + SHA-256 refresh helpers
│       │   ├── rate_limit.py         # Sliding-window API key & auth throttling
│       │   ├── pii_guard.py          # [V2] Microsoft Presidio anonymize/restore
│       │   └── tracing.py            # Langfuse + Prometheus observability
│       ├── db/
│       │   └── tables.py             # Control plane SQLAlchemy ORM models
│       ├── api/routes/
│       │   ├── auth.py, users.py, companies.py, api_keys.py, audit.py
│       │   ├── documents.py, sources.py, health.py
│       │   ├── chat.py               # /chat, /chat/stream, /chat/approve [V2]
│       │   └── external_chat.py      # /external/chat widget endpoint
│       ├── graph/
│       │   ├── multi_agent_graph.py  # LangGraph NexusChatState & Supervisor
│       │   ├── document_agent.py     # Hybrid RAG + Anchor + CRAG gate
│       │   ├── database_agent.py     # Federated Text-to-SQL + Self-Heal + Charting
│       │   ├── api_agent.py          # Declared REST + MCP Tool runner + HITL
│       │   ├── reconciliation_agent.py # [V2] PDF-to-SQL cross-source diff engine
│       │   └── handoff.py            # Cross-specialist fallback controller
│       ├── services/
│       │   ├── ingestion_worker.py, jobs.py, ocr_engine.py, page_extractor.py
│       │   ├── chunker.py, embeddings.py, vector_store.py, anchor_detector.py
│       │   ├── hybrid_search.py      # [V2] BM25 + Dense RRF fusion
│       │   ├── reranker.py           # [V2] Cross-Encoder (bge-reranker-large)
│       │   ├── crag_evaluator.py     # [V2] Faithfulness & groundedness verifier
│       │   ├── sql_safety.py, join_safety.py, value_grounding.py, schema_map.py
│       │   ├── chart_generator.py    # [V2] Recharts JSON spec builder
│       │   ├── memory_store.py       # [V2] Scoped episodic user memory extractor
│       │   └── llm.py, language.py, audit.py, storage.py
│       └── sources/
│           ├── base.py, registry.py, sql_source.py, tabular_source.py, api_source.py
│           └── mcp_client.py         # [V2] Model Context Protocol adapter
└── frontend/src/
    ├── api.js, permissions.js, App.jsx, AppLayout.jsx
    ├── components/
    │   ├── ReasoningTrace.jsx        # [V2] Collapsible agent step inspector
    │   ├── DynamicChart.jsx          # [V2] Recharts bar/line/pie renderer
    │   └── ApprovalCard.jsx          # [V2] Interactive HITL confirmation card
    └── pages/ (DocumentLibrary.jsx, IntegrationsAdmin.jsx, UsersAdmin.jsx, AuditAdmin.jsx, CompaniesAdmin.jsx)
```

---

## 7. Production Deployment, Scaling & Security Topology

```mermaid
flowchart LR
    Client(["Browsers & External Widgets"]) -->|"HTTPS / TLS 1.3"| Nginx["Nginx Reverse Proxy\n(TLS Termination + SSE Buffering Off)"]

    Nginx -->|"/api/*"| APICluster["Stateless FastAPI Replicas\n(Uvicorn Workers + Gunicorn)"]
    Nginx -->|"/*"| StaticFE["React Static Bundle"]

    APICluster <-->|"Read/Write Metadata"| PG[("PostgreSQL Primary\n(app_meta + SKIP LOCKED Queue)")]
    APICluster <-->|"Vector + BM25 Search"| VecDB[("Qdrant / Chroma Server")]
    APICluster -->|"Read-Only SQL"| ERP[("Customer ERP / SQL DBs")]
    APICluster <-->|"Read Parquet"| SharedVol[("Encrypted Shared Volume\n(Uploads & Cleaned Parquet)")]

    WorkerPool["Dedicated Ingestion Worker Pool\n(python -m app.worker)"] <-->|"Claim Jobs"| PG
    WorkerPool -->|"Write Vectors"| VecDB
    WorkerPool <-->|"Read/Write Files"| SharedVol

    APICluster -.->|"Async Traces"| Langfuse["Self-Hosted Langfuse + ClickHouse"]
```

### Configuration Profiles: Free Local vs. Enterprise Cloud

| Subsystem | 100% Free Local Development Profile | Enterprise Production Cluster Profile |
| :--- | :--- | :--- |
| **LLM Engine** | `Ollama` (`qwen2.5:14b` or `llama3.3`) on local GPU | `OpenAI GPT-4o` / `Anthropic Claude 3.5 Sonnet` / `Groq` |
| **Embeddings & Reranker** | Local CPU/GPU (`BAAI/bge-m3` + `bge-reranker-base`) | Dedicated GPU Inference Server (`vLLM` / `TEI`) or Cohere Rerank |
| **OCR Engine** | Local `PyMuPDF` + `Tesseract OCR` | `PyMuPDF` + `Gemini Vision` / Azure Document Intelligence |
| **Vector Store** | Embedded `ChromaDB` on local disk + `rank_bm25` | Clustered `Qdrant` with native sparse+dense hybrid indexing |
| **Control Plane & Data** | Single Docker `PostgreSQL` + embedded `DuckDB` | Managed HA `PostgreSQL` + S3-backed Parquet `DuckDB` |
| **Observability** | Structured JSON logs + Local Docker `Langfuse` | `Langfuse` Cloud / Enterprise + Prometheus + Grafana Alerts |

---

## 8. Plug-and-Play Website Integration & White-Label Customization Architecture

To ensure any company can embed **NexusIQ** into any external website (WordPress, Shopify, React, Next.js, static HTML) in under 2 minutes—and modify its behavior, branding, and tools without touching core codebase logic—the platform introduces an **Embeddable Shadow DOM SDK**, a **Remote Configuration Engine**, and a **Plugin Extension Registry**.

### 8.1 Current V1 Limitation vs. V2 Integration Upgrade
In the V1 codebase (`backend/app/api/routes/external_chat.py`), `/external/chat` is limited to synchronous `run_document_agent()` calls with no session continuity, no SSE streaming, no embeddable UI bundle, and no remote branding/persona engine. V2 solves all four bottlenecks.

### 8.2 Three-Mode Integration Patterns

| Integration Mode | Target Developer / Site | How It Works |
| :--- | :--- | :--- |
| **Mode A: 1-Line Script Tag (Zero-Build Web Component)** | WordPress, Shopify, Webflow, Static HTML | `<script src="https://cdn.nexusiq.ai/widget.v2.js" data-key="mtl_live_..." async></script>` mounts a `<nexusiq-widget>` Custom Element inside an isolated **Shadow DOM** so host CSS never leaks into or breaks the chatbot UI. |
| **Mode B: React / Next.js / Vue Package** | Modern SPA / SSR Web Apps | `npm install @nexusiq/react-widget` exposes `<NexusChatWidget apiKey="..." userContext={{tier: "pro"}} customComponents={{Chart: MyChart}} />` with full theme overrides and event callbacks. |
| **Mode C: Headless REST + SSE API** | Custom Mobile Apps / Bespoke Portals | Teams build 100% custom UIs while consuming `GET /external/config` and `POST /external/chat/stream` directly with `X-API-Key` + `session_id`. |

### 8.3 Remote White-Label Customization Schema (`companies.config`)

Every tenant's widget look, tone, allowed agents, and business webhooks live as validated JSON inside `companies.config` (`TenantWidgetConfig`), editable live via the Admin UI (`PATCH /companies/{id}/widget-config`) with zero redeployment:

```json
{
  "branding": {
    "bot_name": "Acme Support AI",
    "logo_url": "https://acme.com/logo.svg",
    "primary_color": "#0F62FE",
    "accent_color": "#42BE65",
    "theme_mode": "auto",
    "position": "bottom-right",
    "custom_css": ".nx-bubble { border-radius: 16px; }"
  },
  "behavior": {
    "welcome_message": "Hi! Ask me about pricing, docs, or your live order status.",
    "starter_prompts": [
      "What is your enterprise refund policy?",
      "Check order status for #ORD-8821",
      "Compare Pro vs. Enterprise SLA"
    ],
    "persona_prompt": "Be concise, polite, and always offer a link to human support if confidence is low.",
    "fallback_contact_url": "https://acme.com/support",
    "enable_voice": false,
    "enable_charts": true,
    "show_citations": true
  },
  "agent_scope": {
    "allowed_routes": ["documents", "api"],
    "public_table_allowlist": ["public_pricing_tiers"],
    "public_api_operations": ["get_order_status", "get_shipping_eta"]
  },
  "webhooks": {
    "on_lead_captured": "https://hooks.acme.com/nexusiq-lead",
    "on_unanswered_question": "https://hooks.acme.com/nexusiq-gap",
    "on_human_escalation": "https://hooks.acme.com/zendesk-handoff"
  }
}
```

### 8.4 External Widget Lifecycle Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Visitor as Website Visitor
    participant Host as "Host Website (shop.acme.com)"
    participant Shadow as "Shadow DOM Widget (nexusiq-widget)"
    participant Edge as "FastAPI Edge (/external/*)"
    participant Config as "Tenant Config & Origin Guard"
    participant Graph as "Scoped LangGraph Engine"

    Host->>Shadow: Load widget.v2.js with data-key="mtl_live_..."
    Shadow->>Edge: GET /external/config (Header: X-API-Key)
    Edge->>Config: Verify key_hash + Origin in company_websites + Rate Limit
    Config-->>Shadow: Return branding, starter_prompts, allowed_routes
    Shadow-->>Visitor: Render themed launcher & welcome chips (isolated CSS)

    Visitor->>Shadow: Clicks starter prompt or types message
    Shadow->>Edge: POST /external/chat/stream (message, session_id, user_context)
    Edge->>Graph: Invoke Supervisor constrained to agent_scope.allowed_routes
    loop Real-Time SSE
        Graph-->>Shadow: event: stage / token / citations / chart_spec
    end
    Note over Graph,Edge: If confidence < threshold -> fire webhooks.on_human_escalation
```

### 8.5 Developer Extensibility (Plugin & Adapter Architecture)

Developers who clone or fork **NexusIQ** can modify and extend capabilities cleanly without rewriting core orchestration logic:

1. **Decorator-Based Source Connectors (`@register_source_connector`)**:
   - Drop a new file into `backend/app/sources/` (e.g., `shopify_source.py` or `salesforce_source.py`) implementing `BaseSource.discover_schema()` and `BaseSource.execute()`. The registry auto-discovers and exposes it in the Admin UI.
2. **Modular Specialist Nodes (`@register_agent_node`)**:
   - Add new domain specialists (e.g., `billing_agent.py`) and register their routing description + handler; the Supervisor prompt dynamically builds its route catalog from registered active agents.
3. **Tenant-Overrideable Prompt Templates (`prompt_registry.py`)**:
   - Default system prompts (Supervisor, Synthesizer, SQL Generator, CRAG Grader) live in declarative YAML/JSON templates that can be overridden per `company_id` via `companies.config` without editing Python files.
4. **Frontend Slot Overrides**:
   - The React widget and main app accept a `componentRegistry` map so developers can swap out `MessageBubble`, `CitationChip`, or `DynamicChart` with custom design-system components.

