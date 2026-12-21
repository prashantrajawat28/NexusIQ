# NexusIQ — Multi-Agent Enterprise RAG & Federated SQL Intelligence Platform

**NexusIQ** is a zero-trust, multi-tenant conversational intelligence platform that unifies **unstructured documents (Contextual Hybrid RAG)**, **structured data (DuckDB Parquet + 5-Gate `sqlglot` AST Text-to-SQL)**, and **plug-and-play website embedding (Shadow DOM `<nexusiq-widget>`)** behind a real-time **LangGraph** multi-agent orchestrator and **SSE** streaming UI.

---

## Architecture Highlights (Three-Store Isolation)

```mermaid
flowchart TB
    Client["React 18 Architectural Slate UI (Port 5179) | Shadow DOM Widget (<nexusiq-widget>)"] --> Edge

    subgraph Edge["FastAPI Zero-Trust API Edge (Port 8088)"]
        Auth["Argon2id + 15m JWT + Rotating SHA-256 Refresh Cookie + 4-Role RBAC"]
        PII["Inline PII Anonymizer & Pre-Persist Memory Scrub"]
    end

    Edge --> Graph["LangGraph Multi-Agent State Machine (NexusChatState)"]
    Graph --> Doc["Document Agent\nPyMuPDF + OCR + P0 Contextual Chunking + ChromaDB"]
    Graph --> SQL["SQL Agent\nExcel/CSV -> Parquet -> DuckDB + 5-Gate sqlglot AST + Self-Heal"]
    Graph --> MultiHop["Sequential Multi-Hop (Doc -> SQL) & Parallel Reconciliation"]

    Doc --> CRAG["3-Step Clause-Level CRAG\n(Claim-to-Span + Stitching Guard + Calibrated Abstention)"]
    SQL --> CRAG
    MultiHop --> CRAG

    subgraph Stores["Three-Store Isolation"]
        PG[("PostgreSQL `app_meta`\nUsers, Tenants, Fernet Vault, Jobs, Temporal Memory, Audit")]
        Chroma[("ChromaDB Vector Store\nTenant & Privacy-Filtered Contextual Chunks")]
        Duck[("Ephemeral DuckDB + Read-Only SQL\nColumnar Parquet Views (Zero `app_meta` Access)")]
    end

    Auth <--> PG
    Doc <--> Chroma
    SQL <--> Duck
```

---

## Implemented Capabilities (Sprints 1–5)

- **Zero-Trust Control Plane & Multi-Tenancy (`app_meta`):**
  - Isolated PostgreSQL `app_meta` schema managed via Alembic migrations (`0001` → `0004`).
  - Argon2id password hashing, 15-minute HS256 JWTs, rotating SHA-256 `httpOnly` refresh cookies with `family_id` replay-attack revocation, Fernet AES-128-CBC + HMAC-SHA256 credential vault, 4-role RBAC (`viewer`, `member`, `admin`, `super_admin`), admin lockout guards, and append-only `audit_logs`.
- **Async Document Ingestion & Contextual RAG:**
  - Non-blocking `202 Accepted` uploads backed by a PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` job queue with crashed-worker `heartbeat_at` recovery.
  - `PyMuPDF` page-boundary extraction + PNG page thumbnails for clickable citations + Gemini Vision / Tesseract OCR fallback.
  - **P0 Ingestion-Time Contextual Chunking** (`[Document | Section | Page N]` headers) + **P1 Admin Chunk Audit View** (`GET /documents/{id}/chunks`) + strict `(company_id, is_private, uploaded_by_user_id)` ChromaDB filtering.
- **Federated Structured Data & Safe Text-to-SQL:**
  - Automatic `.csv`/`.xlsx` cleaning & compilation to columnar **Parquet** queried via isolated per-tenant **DuckDB** views.
  - **5-Gate `sqlglot` AST Guardrail** (single `SELECT`/`WITH`, zero DDL/DML/host-file functions, tenant table allowlist blocking `app_meta`, no unconditional `CROSS JOIN`, automatic `LIMIT` clamping).
  - `rapidfuzz` value grounding, Business Glossary (`source_aliases`), **Self-Healing SQL retry loop** (up to 3 retries), and deterministic Recharts `chart_spec` generation.
- **LangGraph Multi-Agent Orchestrator, 3-Step CRAG & Temporal Memory:**
  - `StateGraph(NexusChatState)` supporting `conversation`, `documents`, `database`, parallel reconciliation, and **P0 Sequential Multi-Hop (`Doc → SQL` parameterization)**.
  - **3-Step Clause-Level CRAG** (Claim-to-Span mapping, Cross-Chunk Stitching guard, and **Calibrated Abstention** when evidence is missing).
  - **Temporally Versioned Episodic Memory** (`valid_from`, `valid_to`, `superseded_by`, `source_session_id`) with Verifiable Memory Governance (VMG: pre-persist PII scrub + hard `allow_memory_write=False` block for `X-API-Key` external widget traffic).
  - Real-time **SSE** (`POST /chat/stream`) emitting `stage`, `reasoning`, `token`, `sql`, `chart_spec`, `citations`, `approval_request`, and `done`.
- **Architectural Slate React UI & Shadow DOM Widget (`frontend/`):**
  - Built with React 18, Vite, TailwindCSS, and Recharts strictly following [DESIGN.md](./DESIGN.md) (`v2.0` Architectural Slate & Dark Telemetry).
  - All 6 enterprise screens (Agentic Chat with dark `#0F172A` Reasoning Trace & Recharts auto-charts, Document Library + Chunk Audit Drawer, Data Sources & Glossary, Plug-and-Play Widget Studio, Evaluations & Reconciliation, Governance & Audit Ledger) plus standalone Shadow DOM `public/widget.v2.js` (`<nexusiq-widget>`) and **Interactive Demo Mode**.

---

## Quickstart

### 1. Backend API (Port `8088`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# Copy .env.example -> .env and configure DATABASE_URL + OpenAI/Gemini/Groq key (or Ollama)
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.db.seed
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8088 --reload
```
Optional background worker for async document ingestion:
```powershell
.\.venv\Scripts\python.exe -m app.worker
```

### 2. Frontend Console (Port `5179`)
```powershell
cd frontend
npm install
npm run dev -- --port 5179 --host 127.0.0.1
```
Open **`http://127.0.0.1:5179/`** — sign in to your live FastAPI backend on port `8088`, or click **Launch Interactive Demo** to explore all 6 screens offline.

### 3. Run Verification Suite
```powershell
cd backend
.\.venv\Scripts\ruff.exe check app tests alembic
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\alembic.exe upgrade head --sql
```

---

## Documentation & Study Guide
- [PRD_NEXTGEN_CHATBOT.md](./docs/PRD_NEXTGEN_CHATBOT.md) — Product Requirements (`v2.1.0`)
- [SYSTEM_DESIGN_NEXUSIQ.md](./docs/SYSTEM_DESIGN_NEXUSIQ.md) — System Design HLD/LLD & SSE Wire Protocol (`v2.1.0`)
- [DESIGN.md](./DESIGN.md) & [UI_UX_DESIGN_SPEC.md](./docs/UI_UX_DESIGN_SPEC.md) — Architectural Slate & Dark Telemetry Design System
- [V2_UPDATES_AND_COMPETITIVE_ROADMAP.md](./docs/V2_UPDATES_AND_COMPETITIVE_ROADMAP.md) — Research Upgrades & Competitive Positioning
- [STUDY_NOTES_AND_INTERVIEW_GUIDE.md](./docs/STUDY_NOTES_AND_INTERVIEW_GUIDE.md) — Plain-English HLD/LLD Study Notes & Interview Q&A Handbook
