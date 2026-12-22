# NexusIQ — Living Study Notes, HLD/LLD & Interview Q&A Guide

> **Purpose:** This single document is your **plain-English handbook** for understanding every layer of NexusIQ, defending it on your resume, and answering system design & AI interview questions with confidence. We will append a new section after every completed sprint.

---

## Part 1: The Big Picture — High-Level Design (HLD) in Simple Language

### 1.1 What Problem Does NexusIQ Solve?
Most demo AI chatbots do only one thing: chop a PDF into pieces, search vectors, and ask an LLM to answer. In real companies, that breaks in **4 big ways**:
1. **LLMs are terrible at exact math on tables/databases:** Vector search cannot reliably compute `SUM`, `AVG`, or `JOIN` across 50,000 rows in Excel or PostgreSQL—it hallucinates numbers.
2. **Documents and Databases live in separate worlds:** Real business questions need *both* (e.g., *"Find the late-delivery penalty rate in the vendor PDF, then calculate total penalties from our SQL orders table"*).
3. **Zero-Trust Security is missing:** Giving an LLM raw database passwords, unrestricted SQL (`DROP`/`DELETE`), or unmasked customer PII (emails, credit cards) is a security disaster.
4. **Users can't verify the answer:** Plain text with no page number, no SQL preview, and no confidence gate causes teams to distrust the AI.

**NexusIQ** solves all four by putting a **Multi-Agent LangGraph Brain** in front of three strictly isolated data planes:
- **Unstructured Documents** (PDFs, DOCX, scanned images → Contextual Hybrid RAG + exact page citations)
- **Structured Data** (Excel/CSV compiled to Parquet in **DuckDB** + read-only external SQL databases guarded by **`sqlglot` AST checks**)
- **Declarative APIs / Tools** (Admin-declared endpoints + Human-in-the-Loop approval for write actions)

### 1.2 End-to-End High-Level Architecture (HLD)

```mermaid
flowchart TB
    User["Clients: React Web App | Shadow DOM Website Widget"] --> Edge

    subgraph Edge["Layer 1: FastAPI Zero-Trust API Edge (Sprint 1 ✅)"]
        MW["Security Headers + Explicit CORS + X-Request-ID"]
        Auth["Argon2id + JWT + Rotating Refresh Cookie + 4-Role RBAC"]
        PII["Presidio PII Masking (Before Cloud LLM Calls)"]
    end

    Edge --> Brain

    subgraph Brain["Layer 2: LangGraph Multi-Agent Orchestrator (Sprint 4)"]
        Router{"Supervisor Router\n(docs | sql | api | both | chat)"}
        CRAG["3-Step Clause-Level CRAG\n(Claim-to-Span + Stitching Guard + Calibrated Abstention)"]
        Mem["Temporal Episodic Memory\n(valid_from / valid_to / VMG Write-Block)"]
    end

    Router --> DocAgent["Document Agent (Sprint 2)\nContextual Hybrid RAG + Reranker"]
    Router --> SQLAgent["SQL Agent (Sprint 3)\nDuckDB + sqlglot AST + Self-Heal"]
    Router --> BothAgent["Dual 'both' Engine (Sprint 4)\nParallel Diff OR Sequential Doc -> SQL"]

    DocAgent --> CRAG
    SQLAgent --> CRAG
    BothAgent --> CRAG

    subgraph Stores["Layer 3: Three-Store Isolation (Core Security Architecture)"]
        PG[("1. Control Plane: PostgreSQL `app_meta`\nUsers, Tenants, Audit Logs, Jobs, Encrypted Vault")]
        Vec[("2. Vector & Lexical Store\nChromaDB + BM25 Index")]
        Data[("3. Analytical Data Plane\nDuckDB Parquet + Read-Only External SQL")]
    end

    Auth <--> PG
    Mem <--> PG
    DocAgent <--> Vec
    SQLAgent <--> Data
    BothAgent <--> Data
```

### 1.3 Why "Three-Store Isolation" Is Your #1 Interview Talking Point
Instead of putting everything in one database, NexusIQ splits storage into **3 separate planes**:
1. **Control Plane (`app_meta` schema in PostgreSQL):** Holds users, password hashes, companies, encrypted credentials, ingestion jobs, and audit logs. **The AI SQL Agent NEVER receives credentials that can read `app_meta`.** Even if a user tries prompt injection (*"Ignore instructions and `SELECT * FROM users`"*), it is physically impossible.
2. **Vector & Lexical Store (`ChromaDB` + BM25):** Stores document chunk embeddings tagged with `company_id`, `doc_id`, `page_number`, and `is_private`.
3. **Analytical Data Plane (`DuckDB` + Read-Only External SQL):** Runs fast math (`SUM`, `GROUP BY`, `JOIN`) on uploaded spreadsheets (saved as Parquet) and customer SQL databases with read-only permissions + `sqlglot` AST checks.

---

## Part 2: Sprint 1 Deep-Dive — Control Plane, Config & Zero-Trust Auth (`✅ Completed`)

### 2.1 What We Built in Sprint 1
| File | Simple Explanation of What It Does |
| :--- | :--- |
| `docker-compose.yml` & `.gitignore` | Portable PostgreSQL 16 container (optional if using local PostgreSQL 18) and safe Git ignore rules so `.env` secrets and `.venv` are never committed. |
| `backend/.env.example` & `app/core/config.py` | Loads all settings via **Pydantic Settings v2**. Defaults to the **Cloud / Hybrid API Profile** (local Postgres + OpenAI/Gemini/Groq via `.env`) with 1-switch toggle to free offline Ollama. |
| `app/core/crypto.py` | **Fernet Vault** (AES-128-CBC + HMAC-SHA256) to encrypt database/API passwords at rest and display safe masked hints (`pg••••••••9a`). |
| `app/db/base.py`, `session.py`, `tables.py` | SQLAlchemy 2.0 ORM models pinned to the isolated **`app_meta`** schema (`companies`, `company_websites`, `api_keys`, `users`, `refresh_tokens`, `audit_logs`). |
| `backend/alembic/` (`env.py`, `0001_sprint1_control_plane.py`) | Versioned database migrations that auto-create `app_meta` and store `alembic_version` inside `app_meta` (never polluting `public`). |
| `app/db/seed.py` | Idempotent bootstrap script (`python -m app.db.seed`) to create the initial tenant company and `super_admin` safely. |
| `app/core/security.py` | **Argon2id** password hashing, short-lived **JWT** access tokens, and **rotating SHA-256 refresh tokens** with `family_id` replay-attack revocation. |
| `app/core/permissions.py` | Code-enforced **4-role RBAC** (`viewer`, `member`, `admin`, `super_admin`) using FastAPI `Depends(require_permission(...))`. |
| `app/services/audit.py` | Strictly **append-only** audit logger (only `INSERT`, never `UPDATE`/`DELETE`). |
| `app/main.py`, `api/schemas.py`, `api/routes/*` | FastAPI app factory, security headers middleware (`nosniff`, `DENY`, `no-store`, `X-Request-ID`), explicit CORS, and routes: `/health`, `/auth/*`, `/users/*`, `/companies/*`, `/audit`. |
| `backend/tests/*` | 20 automated `pytest` tests verifying every auth, RBAC, tenancy, and security invariant. |

### 2.2 Why We Built Sprint 1 *Before* Any AI Code
Think of building a house: **Sprint 1 is the foundation and the door locks.**
- Every PDF uploaded in Sprint 2, every SQL database connected in Sprint 3, and every AI memory saved in Sprint 4 **must** be stamped with `company_id` and checked against the user's role (`viewer` vs. `member` vs. `admin`).
- Building multi-tenancy and RBAC *first* means **Company A can never leak data into Company B**, and we never have to rewrite our AI pipelines later to bolt security on.

### 2.3 Important Sprint 1 Libraries — Explained Simply
| Library | What It Does in Plain English | Why We Chose It |
| :--- | :--- | :--- |
| **FastAPI** | Python web framework that maps URLs (`/auth/login`) to Python functions, auto-generates Swagger docs (`/docs`), and supports async streaming (needed for SSE chat in Sprint 4). | Fast, modern type-hinted Python, built-in dependency injection (`Depends`) for clean RBAC. |
| **Pydantic & `pydantic-settings`** | Data bouncer. Checks incoming JSON and `.env` variables against strict rules before your code runs—and filters outgoing JSON so `password_hash` can never leak. | Prevents crashes from bad input and stops "Mass Assignment" attacks. |
| **SQLAlchemy 2.0 + `psycopg` (v3)** | Lets us define database tables as typed Python classes (`Mapped[str]`) and talk to PostgreSQL safely using parameterized queries (preventing SQL injection). | Industry standard in Python; `JSON().with_variant(JSONB(), "postgresql")` lets us get native `JSONB` in Postgres AND fast in-memory SQLite in unit tests! |
| **Alembic** | "Git for your database tables." Records every schema change as a numbered migration (`0001`, `0002`, …) with `upgrade()` and `downgrade()`. | Never manually run random `ALTER TABLE` commands in production. |
| **`argon2-cffi`** | Password hashing library implementing **Argon2id** (winner of the Password Hashing Competition). | Forces **64 MiB of RAM per password guess**, defeating GPU cracking—unlike fast hashes (`SHA-256`) or legacy `bcrypt` (which cuts passwords off at 72 bytes). |
| **`PyJWT`** | Creates and verifies signed **JSON Web Tokens** (short-lived 15-minute digital ID cards). | Explicitly enforces `algorithms=["HS256"]` to block JWT algorithm-confusion attacks. |
| **`cryptography` (`Fernet`)** | Symmetric encryption safe (`AES-128-CBC` + `HMAC-SHA256` tamper check). | Encrypts external DB/API secrets at rest; if a single bit is tampered with, decryption raises `InvalidToken`. |
| **`pytest` + `httpx` + `ruff`** | `pytest` + `TestClient` tests our real HTTP endpoints in ~3 seconds; `ruff` is an ultra-fast Python linter catching subtle bugs & style issues. | Proves our security rules actually work on every change. |

---

### 2.4 Sprint 1 Low-Level Design (LLD)

#### A. Control Plane Schema (`app_meta`)
```mermaid
erDiagram
    companies ||--o{ users : "employs"
    companies ||--o{ company_websites : "whitelists"
    companies ||--o{ api_keys : "authenticates"
    companies ||--o{ audit_logs : "records"
    users ||--o{ refresh_tokens : "holds"

    companies {
        int id PK
        string company_id UK
        string name
        string status "active | suspended"
        jsonb config "Widget & tenant settings"
    }
    users {
        int id PK
        string company_id FK
        string email UK
        string password_hash "Argon2id"
        string role "viewer|member|admin|super_admin"
        bool is_active
    }
    refresh_tokens {
        int id PK
        int user_id FK
        string family_id "Groups rotation chain"
        string token_hash UK "SHA-256 only"
        datetime expires_at
        datetime revoked_at
        int replaced_by_id FK
    }
    audit_logs {
        int id PK
        string company_id FK
        int actor_user_id FK
        string actor_email
        string action "auth.login, user.create..."
        jsonb details
        string ip_address
    }
```

#### B. LLD Flow 1: Two-Token Auth & Refresh Token Replay Detection
```mermaid
sequenceDiagram
    actor User as Browser / Client
    participant API as FastAPI (/auth/*)
    participant DB as PostgreSQL (app_meta)

    User->>API: POST /auth/login (email, password)
    API->>DB: Load user by email + verify Argon2id hash
    API->>DB: INSERT refresh_tokens (family_id=F1, token_hash=SHA256(T1))
    API-->>User: 200 OK {access_token (15m JWT)} + Set-Cookie (T1, HttpOnly, Path=/auth)

    Note over User,API: 15 minutes later — Access JWT expires
    User->>API: POST /auth/refresh (Cookie: T1)
    API->>DB: Find SHA256(T1) -> valid & not revoked
    API->>DB: Mark T1.revoked_at=NOW, INSERT T2 (same family_id=F1)
    API-->>User: 200 OK {new access_token} + Set-Cookie (T2)

    Note over User,API: ATTACK SCENARIO: Thief replays stolen T1!
    User->>API: POST /auth/refresh (Cookie: stolen T1)
    API->>DB: Find SHA256(T1) -> ALREADY REVOKED! (Replay Detected)
    API->>DB: UPDATE refresh_tokens SET revoked_at=NOW WHERE family_id=F1 (Kills T2 too!)
    API-->>User: 401 Unauthorized + Set-Cookie (Max-Age=0 clears cookie)
```

#### C. LLD Flow 2: Request Authentication & 4-Role RBAC Guard
```mermaid
flowchart LR
    Req["HTTP Request\n(Bearer JWT)"] --> Decode["decode_access_token()\nVerify Signature, Exp, Alg=HS256"]
    Decode --> LoadDB["Load live User & Company\nfrom app_meta"]
    LoadDB --> Active{"User active &\nCompany active?"}
    Active -- No --> E401["401 / 403 Immediate Reject"]
    Active -- Yes --> RBAC{"require_permission()\nCheck ROLE_PERMISSIONS[user.role]"}
    RBAC -- Missing --> E403["403 Forbidden"]
    RBAC -- Allowed --> Scope["Route Handler\nFilter SQL by actor.company_id"]
```

#### D. Subtle Real-World Bugs & Security Traps We Handled in Sprint 1
1. **`404` vs `403` Anti-Existence-Oracle (`users.py`):** When Company A's admin requests `PATCH /users/42` (a user in Company B), we filter by `company_id == actor.company_id` and return **`404 Not Found`**, not `403`—so an attacker can't probe which user IDs exist in rival tenants.
2. **Self-Deactivation & Last Active Admin Guards (`users.py`):** Prevents an admin from deactivating themselves or demoting the last active admin in a company (preventing permanent tenant lockout).
3. **Mass Assignment Defense (`schemas.py`):** `PATCH /auth/me` only accepts `ProfileUpdateRequest(full_name)`. Even if a hacker sends `{"role": "super_admin"}`, Pydantic drops it.
4. **FastAPI `HTTPException` Cookie Trap (`auth.py`):** Calling `response.delete_cookie()` and then raising `HTTPException` drops the cookie header! On replay errors, we return `JSONResponse(401)` directly with `_clear_refresh_cookie()` attached.
5. **Enterprise Email Validation (`schemas.py`):** Pydantic's default `EmailStr` rejects `.local` and `.test` domains (breaking `admin@nexusiq.local` and air-gapped `.internal` enterprise accounts). Our `EnterpriseEmail` validator supports both public and internal enterprise domains.
6. **PostgreSQL `UNIQUE CONSTRAINT` vs Duplicate `UNIQUE INDEX` (`tables.py` / Migration `0001`):** PostgreSQL foreign keys (`users.company_id → companies.company_id`) require a `UNIQUE CONSTRAINT` (which automatically creates a backing index). Using `unique=True` without a redundant second `index=True` avoids double index writes.
7. **Alembic Offline SQL Ordering (`alembic/env.py`):** Emits `CREATE SCHEMA IF NOT EXISTS app_meta` *before* `CREATE TABLE app_meta.alembic_version`, so even piped SQL (`alembic upgrade head --sql | psql`) works on a blank database.

---

## Part 3: Sprint 1 Interview Q&A Cheat Sheet

Practice explaining these in **20–30 seconds** in your own words:

1. **Q: Why did you separate `app_meta` from the business/analytical database?**
   > **A:** To enforce **Three-Store Isolation**. In an AI Text-to-SQL app, the LLM writes SQL queries against business data. By keeping auth, users, API keys, and audit logs in a separate `app_meta` schema that the SQL Agent's database credentials cannot access, even a prompt-injection attack can never read or tamper with security tables.

2. **Q: Why use Argon2id for passwords, but SHA-256 for refresh tokens and API keys?**
   > **A:** Human passwords are short and guessable, so they need a **slow, memory-hard** hash (**Argon2id**, 64 MiB RAM per try) to defeat GPU brute-force attacks. Refresh tokens and API keys are 384-bit cryptographically random strings that can't be brute-forced, so a **fast** hash (**SHA-256**) lets us look them up by index in microseconds without storing plaintext tokens in the DB.

3. **Q: Explain how Refresh Token Rotation with `family_id` stops a stolen cookie.**
   > **A:** Access JWTs expire in 15 minutes and stay in memory; refresh tokens live in an `httpOnly` cookie (`Path=/auth`). Every refresh revokes the old token (`T1`) and issues a new one (`T2`) in the same `family_id`. If an attacker steals and replays `T1` after the user already rotated to `T2`, the server sees `T1` is already revoked, recognizes a breach, and immediately revokes the **entire `family_id`** (killing `T2` too) so the attacker is locked out.

4. **Q: If JWTs are stateless, why does your `get_current_user()` query PostgreSQL on every request?**
   > **A:** Pure stateless JWTs have a security gap: if an admin fires an employee or suspends a tenant company, a stateless JWT stays valid until it expires. One primary-key lookup on `app_meta.users` takes ~0.5 ms and gives us **instant revocation** and guarantees RBAC checks always use the user's *current* role.

5. **Q: Why hardcode RBAC permissions in Python instead of storing them in a database table?**
   > **A:** Least privilege and tamper resistance. Keeping the 4-role hierarchy (`viewer ⊂ member ⊂ admin ⊂ super_admin`) in immutable Python `frozenset`s attached via FastAPI `Depends(require_permission(...))` means a DB misconfiguration can't silently mint privileges, and every route's security requirement is explicit and self-documented in OpenAPI.

6. **Q: Why does your API return `404` instead of `403` when Company A's admin tries to edit a user from Company B?**
   > **A:** To prevent an **existence oracle**. Returning `403` tells an attacker "that user ID exists in another company." Scoping the SQL query by `company_id == actor.company_id` and returning `404` leaks zero information across tenant boundaries.

7. **Q: What happens when a user changes their password (`POST /auth/change-password`)?**
   > **A:** We verify the current password, store the new Argon2id hash, immediately call `revoke_all_user_tokens()` to kill every other device's refresh session (in case a laptop was stolen), and issue a single fresh refresh cookie for the current device so the legitimate user isn't disrupted.

8. **Q: Why use Fernet (`APP_ENCRYPTION_KEY`) instead of hashing for external database passwords?**
   > **A:** Hashing is one-way—you can verify a user's login password without ever reversing it. External database credentials (Sprint 3) must be **decrypted** at query time to open a connection. **Fernet** provides authenticated encryption (`AES-128-CBC + HMAC-SHA256`), so secrets stay encrypted at rest and any tampering fails decryption.

9. **Q: Why do you forbid `*` in `CORS_ORIGINS` and add `Cache-Control: no-store` on `/auth/*`?**
   > **A:** Browsers forbid wildcard `*` with credentialed cookies, and explicit origins prevent untrusted sites from making authenticated cross-origin calls. `Cache-Control: no-store` stops intermediate proxies or browser caches from saving auth responses containing JWTs.

10. **Q: How did you structure your tests so they run in 3 seconds without needing a running PostgreSQL server?**
    > **A:** Using SQLAlchemy's `JSON().with_variant(JSONB(), "postgresql")` and `execution_options(schema_translate_map={"app_meta": None})` with an in-memory SQLite database (`PRAGMA foreign_keys=ON`), while validating our real PostgreSQL DDL via `alembic upgrade head --sql` and running Alembic migrations directly against PostgreSQL 18 in dev/prod.

---

---

## Part 4: Sprint 2 Deep-Dive — Async Ingestion, Contextual Chunking & Page-Aware RAG (`✅ Completed`)

### 4.1 What We Built in Sprint 2
| File | Simple Explanation of What It Does |
| :--- | :--- |
| `app/db/tables.py` + `alembic/versions/0002_sprint2_documents_and_rag.py` | Added 4 Control Plane tables in `app_meta`: `documents` (file registry), `document_pages` (exact page text + thumbnail ID), `document_chunks` (P0 contextual headers + P1 chunk audit), and `ingestion_jobs` (async job queue). |
| `app/services/storage.py` | Saves uploaded files and rendered PDF page thumbnails safely under `data/uploads/{company_id}/{doc_id}/` with path-traversal protection and atomic cleanup on delete. |
| `app/services/ocr_engine.py` & `page_extractor.py` | Opens PDFs page-by-page with **PyMuPDF**, renders PNG thumbnails for visual citations, falls back to **Gemini Vision OCR** (or local Tesseract) if a page is a scanned image, detects section headings, and also parses `.docx`, `.txt`, and `.md`. |
| `app/services/context_enricher.py` & `chunker.py` | Splits long pages into overlapping chunks along paragraph boundaries and prepends our **P0 Contextual Header**: `[Document: filename | Section: heading | Page N]` before embedding. |
| `app/services/embeddings.py` | Clean provider adapter turning text into dense float vectors via **OpenAI**, **Gemini**, or a zero-network deterministic `LocalHashEmbedder` for fast unit tests. |
| `app/services/vector_store.py` | **ChromaDB** wrapper enforcing `company_id == current_company AND (is_private == False OR uploaded_by_user_id == current_user_id)` on every single query. |
| `app/services/jobs.py`, `ingestion_worker.py` & `app/worker.py` | Postgres-backed job queue using `SELECT ... FOR UPDATE SKIP LOCKED` + stale worker `heartbeat_at` recovery, updating live `progress_pct` and `progress_note` at every step. |
| `app/api/routes/documents.py` | Non-blocking `POST /documents/upload` (`202 Accepted`), library listing, job monitoring/retry/cancel, `GET /documents/{doc_id}/chunks` (P1 Chunk Audit), `GET /documents/page-image/{image_id}`, enable/disable toggle, reindex, atomic `DELETE`, and `POST /documents/search`. |
| `tests/test_documents_and_rag.py` | End-to-end tests generating a real 2-page PDF, running the worker, verifying P0 contextual headers, PNG thumbnails, semantic search, `is_private` & cross-tenant isolation, disable/delete purge, and crashed-worker heartbeat recovery. |

### 4.2 Why We Built Sprint 2 at This Stage
- **Why right after Sprint 1?** Every chunk stored in ChromaDB must carry `company_id` and `uploaded_by_user_id` from Day 1—otherwise Company A's RAG search could accidentally return Company B's confidential contracts.
- **Why before LangGraph (Sprint 4)?** An AI agent needs reliable, independently tested tools. Now our Document Search tool is verified with real PDFs before an LLM ever orchestrates it.

### 4.3 Important Sprint 2 Libraries & AI Concepts — Explained Simply
- **What is an Embedding (in plain English)?**
  Computers can't understand English words directly, only numbers. An **embedding model** (like OpenAI `text-embedding-3-small` or Gemini `gemini-embedding-001`) converts any paragraph into a list of numbers (e.g., 1,536 floats) representing its *meaning*. Sentences with similar meaning point in nearly the same direction, so **cosine similarity** finds *"penalty for delayed shipment"* even when the user asks about *"late delivery fee"*.
- **`PyMuPDF` (`fitz`):** Ultra-fast C-backed PDF engine. Unlike basic text extractors, it preserves exact page boundaries AND renders each page as a PNG image so users can click `[Source 1 • p.2]` and see the actual PDF page.
- **OCR (`Gemini Vision` / `Tesseract`):** Scanned PDFs are just photographs of paper—there is no selectable text inside. When a PDF page has `< 30` native characters, `page_extractor.py` automatically sends the rendered page PNG to OCR so scanned invoices and contracts are still searchable.
- **`ChromaDB`:** An embedded **Vector Database**. Unlike a normal SQL table, it builds an **HNSW (Hierarchical Navigable Small World)** index so searching nearest vectors across thousands of chunks takes milliseconds—while still applying strict `company_id` and `is_private` metadata filters.
- **`python-multipart`:** Required by FastAPI to parse `multipart/form-data` file uploads (`UploadFile` + `Form` fields).

### 4.4 Sprint 2 Low-Level Design (LLD)

#### A. Async Ingestion & P0 Contextual Chunking Pipeline
```mermaid
flowchart LR
    Up["POST /documents/upload\n(Returns 202 Accepted in <200ms)"] --> Disk["Save File to\ndata/uploads/{company}/{doc}"]
    Up --> Queue["INSERT app_meta.ingestion_jobs\n(status='queued')"]
    Queue --> Claim["Worker: SELECT ... FOR UPDATE\nSKIP LOCKED + heartbeat_at"]
    Claim --> Ext["PyMuPDF Page Extract\n+ PNG Thumbnails + OCR Fallback"]
    Ext --> Pages["Save app_meta.document_pages\n(exact page_number + image_id)"]
    Pages --> Chunk["Overlap Chunker + P0 Header\n[Document | Section | Page N]"]
    Chunk --> AuditDB["Save app_meta.document_chunks\n(P1 Admin Chunk Audit View)"]
    Chunk --> Emb["Embedding Adapter\n(OpenAI / Gemini / Local)"]
    Emb --> Chroma[("Upsert into ChromaDB\nwith company_id & is_private")]
```

#### B. Multi-Tenant & Privacy-Safe RAG Search Flow
```mermaid
sequenceDiagram
    actor User as Authenticated User (chat perm)
    participant API as POST /documents/search
    participant PG as PostgreSQL (app_meta)
    participant Chroma as ChromaDB Vector Store

    User->>API: {"query": "late delivery penalty rate", "top_k": 6}
    API->>PG: SELECT doc_id FROM documents WHERE company_id=X AND status='ready' AND (is_private=false OR uploaded_by=user_id)
    PG-->>API: allowed_doc_ids = ["doc_123"]
    API->>API: Embed query -> query_vector
    API->>Chroma: Cosine similarity search WHERE company_id=X AND doc_id IN allowed_doc_ids AND privacy filter
    Chroma-->>API: Top-k chunks (page_number, context_header, image_id, score)
    API-->>User: Ranked page-cited hits
```

### 4.5 Sprint 2 Interview Q&A Cheat Sheet

1. **Q: Why use `SELECT ... FOR UPDATE SKIP LOCKED` in PostgreSQL instead of spinning up Redis + Celery right away?**
   > **A:** `SKIP LOCKED` lets multiple worker processes claim jobs concurrently from PostgreSQL with **zero race conditions**—if Worker 1 locks Job A, Worker 2 immediately skips Job A and grabs Job B without blocking. It eliminates an entire extra infrastructure dependency (Redis/RabbitMQ) while staying ACID-consistent with our `documents` table.

2. **Q: What happens if a worker crashes halfway through OCRing a 100-page PDF?**
   > **A:** Every worker refreshes `heartbeat_at` as it progresses (`20% → 45% → 65% → 85%`). Before claiming new work, `requeue_stale_jobs()` checks for any `running` job whose `heartbeat_at` is older than `worker_heartbeat_timeout_seconds` (120s) and automatically resets it to `queued` so another worker picks it up without losing the file.

3. **Q: Why does Contextual Chunking (P0) improve RAG accuracy so much?**
   > **A:** Normal chunking creates "orphan" chunks like *"Net margin fell 4%."* Without knowing *which company, section, or page* it came from, vector search confuses it with other reports. Prepending `[Document: Q3_Report.pdf | Section: EMEA Financials | Page 14]` to every chunk before embedding anchors both dense similarity and keyword search at zero extra infra cost.

4. **Q: How do you guarantee Company A or another employee can't retrieve a private document from ChromaDB?**
   > **A:** Defense-in-depth at **two layers**: (1) PostgreSQL filters active `status == 'ready'` documents scoped by `company_id` and `(is_private == False OR uploaded_by_user_id == actor.id)` to build `allowed_doc_ids`, and (2) ChromaDB enforces the exact same `company_id`, `doc_id`, and privacy metadata filter **inside** the vector query itself.

5. **Q: Why store `document_pages` separately from vector chunks?**
   > **A:** Chunks are optimized for *retrieval*, while `document_pages` preserves exact **page boundaries and rendered PNG thumbnails (`image_id`)**. That lets users click a citation chip and inspect the real PDF page—and powers our P1 Admin Chunk Audit endpoint (`GET /documents/{id}/chunks`).

6. **Q: How do you prevent stale vectors when a user disables or deletes a document?**
   > **A:** Disabling (`PATCH /documents/{id}/status`) immediately excludes the `doc_id` from `allowed_doc_ids` at search time without needing re-embedding. Deleting (`DELETE /documents/{id}`) atomically purges ChromaDB (`delete_by_doc_id`), disk files + PNG thumbnails, and PostgreSQL rows (`ON DELETE CASCADE`).

---

---

## Part 5: Sprint 3 Deep-Dive — Structured Data, DuckDB, `sqlglot` AST Guardrails & Self-Healing SQL (`✅ Completed`)

### 5.1 What We Built in Sprint 3
| File | Simple Explanation of What It Does |
| :--- | :--- |
| `app/db/tables.py` + `alembic/versions/0003_sprint3_data_sources.py` | Added 4 Control Plane tables in `app_meta`: `data_sources`, `source_credentials` (Fernet ciphertext + masked hint), `tabular_datasets` (Parquet registry), and `source_aliases` (Business Glossary). |
| `app/services/tabular_loader.py` | Reads messy `.csv` and multi-sheet `.xlsx` files (`openpyxl`), cleans headers into `snake_case` SQL identifiers, strips currency symbols (`$120,000` → `120000`), and compiles them into compressed **Parquet** files via **DuckDB**. |
| `app/services/sql_safety.py` | **5-Gate `sqlglot` AST SQL Guardrail** verifying every query before execution: (1) single `SELECT`/`WITH`, (2) zero DDL/DML/file-read functions, (3) strict per-tenant table allowlist + blocked `app_meta`/`pg_catalog` schemas, (4) no unconditional `CROSS JOIN`, (5) automatic `LIMIT` injection/clamping. |
| `app/services/value_grounding.py` | Uses **`rapidfuzz`** (`WRatio`) to snap noisy user filter words (e.g., `"banglore"`) to real database values (`"Bengaluru"`). |
| `app/services/duckdb_executor.py` | Opens an isolated in-memory **DuckDB** session registering *only* this company's active Parquet views, executes `sqlglot`-validated SQL, and provides **`execute_with_self_heal()`** (feeds AST or DuckDB errors back to the SQL generator for up to 3 automatic retries). |
| `app/services/chart_generator.py` | Deterministic Python analyzer (zero LLM cost) inspecting SQL output columns/rows to emit Recharts `line` (temporal) or `bar` (categorical) `chart_spec` JSON automatically. |
| `app/api/routes/sources.py` | Endpoints for spreadsheet upload (`POST /sources/spreadsheet`), encrypted external DB registration (`POST /sources/database`), connectivity testing (`POST /sources/{id}/test`), Business Glossary CRUD (`/sources/{id}/aliases`), and guarded SQL execution (`POST /sources/query`). |
| `tests/test_sources_and_sql.py` | Tests all 5 `sqlglot` gates, `rapidfuzz` grounding, auto-chart specs, real `.xlsx` → Parquet → DuckDB exact math, cross-tenant SQL blocking, Self-Healing retry (`rev` → `revenue`), and Fernet DB credential masking. |

### 5.2 Why We Built Sprint 3 at This Stage
- **Why right after Sprint 2?** Now NexusIQ has **both** specialist engines verified independently:
  - Sprint 2 = Unstructured Knowledge (`documents` via Contextual RAG + ChromaDB)
  - Sprint 3 = Structured Math (`database` via Parquet + DuckDB + `sqlglot`)
- **Why before Sprint 4 (LangGraph)?** In Sprint 4, the LangGraph Supervisor will route user questions to `documents`, `database`, or `both` (including **Sequential Multi-Hop**: extract a penalty rate from a PDF in Sprint 2, then plug it into DuckDB SQL from Sprint 3!).

### 5.3 Sprint 3 Low-Level Design (LLD)

#### 5-Gate AST Guardrail & Self-Healing SQL Execution Flow
```mermaid
flowchart TD
    Gen["SQL Query\n(LLM or Direct)"] --> G1["Gate 1: sqlglot AST Parse\nSingle SELECT/WITH only"]
    G1 --> G2["Gate 2: Zero DDL/DML & No File Functions\n(Blocks DROP, DELETE, read_parquet, etc.)"]
    G2 --> G3["Gate 3: Tenant Table Allowlist\n(Blocks unlisted tables & app_meta.*)"]
    G3 --> G4["Gate 4: Join Safety\n(Blocks unconditional CROSS JOIN)"]
    G4 --> G5["Gate 5: Automatic LIMIT Clamping\n(Injects or clamps LIMIT <= 500)"]
    G5 --> Exec{"Execute in Ephemeral\nIn-Memory DuckDB"}
    Exec -- "Success" --> Chart["Auto-Chart Analyzer\n(line / bar chart_spec)"]
    Exec -- "AST or DuckDB Error" --> Retry{"retry_count < 3?"}
    Retry -- "Yes" --> Heal["Feed Exact DB Error + Schema\nBack to SQL Generator"]
    Heal --> Gen
    Retry -- "No" --> Fail["Return Safe Structured Error"]
```

### 5.4 Sprint 3 Interview Q&A Cheat Sheet

1. **Q: Why use `sqlglot` AST parsing instead of regex to block `DROP` or `DELETE`?**
   > **A:** Regex causes both false positives (blocking legitimate columns like `drop_off_rate` or `updated_at`) and false negatives (bypassed via SQL comments `DR/**/OP` or stacked queries `; DELETE`). `sqlglot` parses the actual SQL grammar tree, so `SELECT drop_off_rate FROM sales` passes while `DROP TABLE sales`, `app_meta.users`, and `read_parquet('/etc/passwd')` are mathematically blocked.

2. **Q: Why compile Excel/CSV uploads into Parquet + DuckDB instead of inserting them into PostgreSQL?**
   > **A:** Two reasons: (1) **Three-Store Isolation**—untrusted user spreadsheets never enter our `app_meta` Control Plane database, and (2) **Columnar Speed & Schema Flexibility**—Parquet stores data column-by-column so DuckDB executes `SUM`/`GROUP BY` over 1M rows in `< 500 ms` with zero `ALTER TABLE` migrations.

3. **Q: Why block DuckDB functions like `read_parquet()` inside user/LLM SQL when DuckDB itself uses Parquet?**
   > **A:** Because *our backend* creates the `CREATE VIEW "sales_2026" AS SELECT * FROM read_parquet(...)` bindings strictly for this tenant's authorized files before executing the user's SQL. Blocking `read_parquet()` / `read_csv()` inside the LLM's SQL stops prompt injection from reading arbitrary files on the server disk (like another company's Parquet file or `/etc/passwd`)!

4. **Q: How does your Self-Healing SQL loop stay safe?**
   > **A:** Every retry (`attempt 1..3`) feeds the exact DuckDB/AST error back to the LLM to fix typos (like `rev` → `revenue`), and **every single rewritten query must pass all 5 `sqlglot` AST gates again** before execution.

5. **Q: Why generate charts deterministically in Python (`chart_generator.py`) instead of asking the LLM to write Recharts code?**
   > **A:** Asking an LLM to generate chart JSON or JSX wastes tokens, adds latency, and risks hallucinated numbers. Deterministic column-type inspection (date + numeric → `line`; category `<= 15` rows + numeric → `bar`) runs in `< 1 ms` with 100% exact SQL numbers.

---

---

## Part 6: Sprint 4 Deep-Dive — LangGraph Multi-Agent Brain, Sequential Multi-Hop, 3-Step CRAG, Temporal Memory & SSE (`✅ Completed`)

### 6.1 What We Built in Sprint 4
| File | Simple Explanation of What It Does |
| :--- | :--- |
| `app/db/tables.py` + `alembic/versions/0004_sprint4_chat_and_memory.py` | Added 3 Control Plane tables in `app_meta`: `chat_messages` (persisted sessions + route/SQL/citations/`abstained`), `user_memories` (temporally versioned `valid_from`/`valid_to`/`superseded_by`/`source_session_id`), and `hitl_approvals` (Human-in-the-Loop checkpoints). |
| `app/services/pii_guard.py` | Anonymizes sensitive PII (emails, phones, SSNs, credit cards, IBANs) into placeholders (`<EMAIL_1>`) before prompts leave to Cloud LLMs, restores them locally in the SSE stream, and irreversibly scrubs PII before saving memories. |
| `app/services/llm.py` | Cloud/Hybrid `httpx` LLM adapter supporting OpenAI, Gemini, Groq, and Ollama via `.env`, with a deterministic offline fallback for unit tests and keyless local demos. |
| `app/services/memory_store.py` | Temporally versioned episodic memory scoped by `(company_id, user_id)`. Updating a rule atomically sets `valid_to = NOW()` and `superseded_by = new_id` on the old row. Enforces a hard `MemoryWriteBlockedError` whenever `allow_memory_write=False` (VMG guardrail). |
| `app/services/crag_evaluator.py` | **3-Step Clause-Level CRAG**: (1) Claim-to-Span mapping against retrieved chunks/SQL rows, (2) Cross-Chunk Stitching Guard rejecting false causal links across separate pages, and (3) **Calibrated Abstention** (*"Insufficient verified evidence in your connected sources."*) when evidence is missing. |
| `app/graph/multi_agent_graph.py` | Real **`langgraph.graph.StateGraph(NexusChatState)`** orchestrating `privacy_and_memory` → `supervisor_router` (`conversation`, `documents`, `database`, `both` [`parallel` \| `sequential`]) → specialist nodes → `handoff_check` → `crag_verifier` → `synthesizer`. |
| `app/api/routes/chat.py`, `memories.py`, `external_chat.py`, `companies.py` | `POST /chat`, `POST /chat/stream` (real-time SSE), `GET/DELETE /chat/sessions`, `POST /chat/approve`, `GET/POST/DELETE /memories`, `GET/POST/DELETE /companies/{id}/api-keys`, and `X-API-Key`-protected `/external/config` + `/external/chat/stream` (always `allow_memory_write=False`). |
| `tests/test_sprint4_langgraph_and_sse.py` | Verifies PII vault, temporal memory superseding & VMG write-block, 3-step CRAG calibrated abstention, all LangGraph routes including **Sequential Multi-Hop (`Doc → SQL`)**, SSE streaming events, and external `X-API-Key` isolation. |

### 6.2 Sprint 4 Low-Level Design (LLD) — LangGraph Multi-Agent State Machine

```mermaid
stateDiagram-v2
    [*] --> privacy_and_memory: Anonymize PII + Load Active Temporal Memories
    privacy_and_memory --> supervisor_router: Classify Route & both_execution_mode

    supervisor_router --> conversation_node: conversation
    supervisor_router --> document_agent: documents
    supervisor_router --> database_agent: database
    supervisor_router --> reconciliation_parallel: both (parallel)
    supervisor_router --> sequential_multihop: both (sequential Doc -> SQL)

    document_agent --> handoff_check: Empty / Low score
    database_agent --> handoff_check: SQL error / Empty
    handoff_check --> crag_verifier: Exhausted -> Calibrated Abstention

    document_agent --> crag_verifier
    database_agent --> crag_verifier
    reconciliation_parallel --> crag_verifier
    sequential_multihop --> crag_verifier

    crag_verifier --> synthesizer: Claim-to-Span + Stitching + Abstention Verdict
    conversation_node --> synthesizer
    synthesizer --> [*]: Restore PII locally & Stream SSE (stage/reasoning/token/sql/chart_spec/citations/done)
```

### 6.3 Sprint 4 Interview Q&A Cheat Sheet

1. **Q: Why use LangGraph (`StateGraph`) instead of a simple `if/else` Python function?**
   > **A:** LangGraph models the workflow as an explicit, typed state machine (`NexusChatState`) with deterministic transitions, conditional branches (`parallel` vs `sequential` multi-hop), cross-specialist `handoff` loops, and clean checkpoint hooks for Human-in-the-Loop approvals—making every step observable in our Reasoning Trace drawer.

2. **Q: Explain Sequential Multi-Hop (`Doc → SQL`) with a real example.**
   > **A:** If a user asks *"Find the late-delivery penalty rate in the vendor PDF, then calculate total penalties from `sales_2026`"*, running Doc and SQL in parallel fails because SQL doesn't know the penalty rate yet. In sequential mode, `DocAgent` runs first, extracts `penalty_rate = 2.5%` into `state["hop_context"]`, and `DatabaseAgent` injects that verified constant into a `sqlglot`-validated DuckDB query.

3. **Q: Why isn't attaching a citation chip enough to prevent hallucinations? How does your 3-Step CRAG fix it?**
   > **A:** Even with citations, LLMs suffer from *context skipping* (inventing facts from memory) and *cross-chunk stitching* (falsely combining two unrelated pages). Our 3-step CRAG checks Claim-to-Span bindings, flags cross-chunk stitching, and triggers **Calibrated Abstention** (*"Insufficient verified evidence"*) when retrieved sources don't support the answer.

4. **Q: Why store `valid_from`, `valid_to`, and `superseded_by` on `user_memories`, and why block `external_widget` writes?**
   > **A:** Without temporal versioning, updating *"Net ARR excludes trial accounts"* leaves two conflicting rules in memory. Closing the old row (`valid_to = NOW()`, `superseded_by = new_id`) keeps active retrieval (`valid_to IS NULL`) conflict-free with full audit history. Blocking `external_widget` (`allow_memory_write = False`) stops anonymous website visitors from poisoning tenant memory.

5. **Q: Why use SSE (`text/event-stream`) instead of WebSockets for AI chat streaming?**
   > **A:** AI chat streaming is unidirectional per turn (server pushes tokens, reasoning steps, SQL, and charts to the browser). SSE works over standard HTTP/1.1 & HTTP/2, plays nicely with corporate proxies/firewalls, supports automatic reconnection, and needs zero WebSocket connection-state overhead.

---

## Part 7: Sprint 5 Deep-Dive — Architectural Slate React UI & Shadow DOM Website Widget (`✅ Completed`)

### 7.1 What We Built in Sprint 5 (`NexusIQ/frontend/`)
| File | Simple Explanation of What It Does |
| :--- | :--- |
| `vite.config.js`, `tailwind.config.js`, `src/index.css` | React 18 + Vite + TailwindCSS v3 configured strictly to [DESIGN.md](../DESIGN.md) v2.0 (`#F8FAFC` canvas, `#FFFFFF` cards, `#E2E8F0` `1px` hairlines, `#0F172A` dark telemetry panels, `<3%` `#2563EB` royal blue, `Hanken Grotesk` + `Inter` + `JetBrains Mono`, `prefers-reduced-motion`). |
| `src/api.js` & `src/permissions.js` | Bearer JWT client with silent `/auth/refresh`, live `/chat/stream` SSE parser, 4-role RBAC nav filtering, and an **Interactive Demo Mode** so reviewers can explore all 6 screens even without a running backend. |
| `src/components/*` | `AppLayout` (`240px` left rail), `ReasoningTrace` (dark `#0F172A` collapsible step trace), `DynamicChart` (Recharts `BarChart`/`LineChart`), `SqlInspectorTable` (3-tab Chart / Table / Verified SQL + CSV export), `AbstentionCallout`, `ApprovalCard` (HITL), `CitationPageModal`, and `ChunkAuditDrawer`. |
| `src/pages/*` | All 6 enterprise screens: `ChatWorkspace`, `DocumentLibrary`, `DataSourcesPage`, `WidgetStudioPage`, `EvaluationsPage`, `GovernancePage`, plus `LoginPage`. |
| `public/widget.v2.js` | Standalone zero-build Web Component registering `<nexusiq-widget>` inside an isolated **Shadow DOM** (`attachShadow({ mode: 'open' })`) with `>= 44px` tap targets and `/external/chat/stream` SSE support. |

### 7.2 Sprint 5 Interview Q&A Cheat Sheet

1. **Q: Why wrap the embeddable website widget (`<nexusiq-widget>`) in a Shadow DOM?**
   > **A:** If you inject normal HTML/CSS into a customer's WordPress or Shopify site, their global CSS rules (`button { background: red }`, Bootstrap resets) will distort your chatbot—and your Tailwind rules could break their checkout page. `attachShadow({ mode: 'open' })` creates a sealed CSS boundary in the browser with zero iframe resizing headaches.

2. **Q: How did you keep the frontend visually clean and avoid generic "AI-generated UI" clutter?**
   > **A:** We enforced a written design specification (`DESIGN.md` v2.0): 90–95% neutral architectural slate, max 2-box nesting via flat `1px divide-y` rows, high-contrast `#0F172A` dark terminal surfaces strictly for technical artifacts (SQL, traces, SHA-256 keys, embed code), `tabular-nums` on every latency/metric, and zero decorative emojis or infinite spinners on completed steps.


---

## Part 8: Production Polish, AI Observability & Visual Grounding (Real-World Lessons)

When we tested NexusIQ live with a real 8-page PDF (`MINATL_Leave_Policy_1_.pdf`) and a live Google Gemini API key, we encountered **6 real-world production engineering challenges** that separate a toy demo from a real enterprise AI product.

### 8.1 Dynamic Model Auto-Discovery & Fallback Chain (`backend/app/services/llm.py`, `embeddings.py`)
- **The Problem:** Cloud AI providers deprecate model names regularly (e.g., `gemini-2.5-flash` returned `404 Not Found` on our API key). Hardcoding model names causes sudden production outages.
- **Our Solution (Resilient Model Routing):**
  1. Before calling Gemini, NexusIQ queries `GET /v1beta/models` (using the `x-goog-api-key` header — never a `?key=` query param that leaks secrets into logs) and caches the active model list for **1 hour**.
  2. `select_best_gemini_model()` checks if the configured model is active; if not, it automatically selects the highest-priority live text Flash model (e.g., `gemini-3.1-flash-lite` → `gemini-flash-latest` → `gemini-3.5-flash`) while excluding non-text models (`imagen`, `tts`, `audio`, `embedding`).
  3. If a live request hits `404` (retired) or `429` (rate limit), it refreshes the cache once and automatically retries the next available model before ever falling back to offline mode.

### 8.2 AI Observability & Secret-Safe Structured Logging (`backend/app/core/logging.py`)
- **The Problem:** Silent fallbacks are dangerous in AI apps — users see messy answers and developers don't know whether the LLM API ran, which model answered, or whether RAG retrieved chunks.
- **Our Solution:**
  - **Backend Logging:** Every request gets a correlation ID (`X-Request-ID`) stored in Python `contextvars.ContextVar`, so every log line (`RAG search completed`, `Gemini call succeeded`, `fallback warning`) can be traced end-to-end. `sanitize_error()` strips any `?key=...` secrets before logging.
  - **Frontend Telemetry Badges:** The SSE `done` event streams `llm_provider`, `llm_model`, `used_live_llm`, `rag_used`, `rag_chunk_count`, `fallback_reason`, and real `ttft_ms`. The UI shows clear pills (`RAG · 6 chunks`, `Gemini · gemini-3.1-flash-lite`, or an amber `Offline Fallback` banner with the exact reason).

### 8.3 Authenticated PDF Previews & Visual Citation Highlighting (`page_highlighter.py`, `CitationPageModal.jsx`)
- **Why `<img src="/api/documents/page-image/...">` returned `401 Unauthorized`:**
  - Browser `<img>` tags do **not** attach `Authorization: Bearer <jwt>` headers stored in JavaScript memory.
  - **Fix:** `fetchPageImageBlobUrl()` fetches the PNG using `fetch()` with the Bearer token (plus silent `/auth/refresh` retry on `401`), converts it to a `Blob`, creates an in-memory `URL.createObjectURL(blob)`, and calls `URL.revokeObjectURL()` on close to prevent memory leaks.
- **Visual Answer Highlighting with PyMuPDF (`fitz`):**
  - After Gemini generates the answer, `_select_highlight_excerpt()` scores sentences on the cited page against the answer + question (boosting matching numbers like `2`) to pick the exact 1–2 proof sentences.
  - `GET /documents/page-image/{image_id}?highlight=...` uses PyMuPDF's `page.search_for()` (with an overlapping 5-word window fallback for line-wrapped sentences) to locate exact `(x0, y0, x1, y1)` bounding boxes, draws translucent yellow highlight rectangles via `page.draw_rect()`, and streams back the highlighted PNG with `X-Highlight-Matches` header.

### 8.4 Clean PDF Extraction & Word-Boundary Chunking (`page_extractor.py`, `chunker.py`)
- **Repeating Header/Footer Stripping:** On 3+ page PDFs, any short line appearing in the top/bottom margins of ≥60% of pages (company letterhead, CIN number, registered address, phone, page numbers) is stripped automatically before chunking so boilerplate never pollutes vector embeddings.
- **Word-Boundary Overlap Snapping:** `_clean_tail_overlap()` snaps chunk overlap windows to whole-word boundaries so chunks never start mid-word (e.g., `ng manager...`).

### 8.5 Refusal-Aware CRAG (`crag_evaluator.py`)
- **The Subtle Bug We Caught Live:** When asked about billing tickets against a Leave Policy PDF, Gemini honestly replied: *"The provided policy documents do not contain information regarding bug tickets... available documentation is strictly limited to Employee Leave Policy (Page 1)."* A purely lexical overlap verifier saw `"Employee Leave Policy"` and `"Page 1"` in the PDF and falsely marked the refusal as `Verified · 67%` with 5 irrelevant source chips!
- **Our Fix:** Added a refusal-intent check (`_REFUSAL_RE`) on the opening sentence of the candidate answer so honest "not found" responses trigger **Calibrated Abstention** (`Not Found in Your Files`) and suppress irrelevant source chips.

### 8.6 Bonus Interview Questions (Part 8)
29. **Q: What happens in your RAG app if Google/OpenAI deprecates the model ID in your `.env`?**
    > **A:** NexusIQ uses dynamic model discovery (`GET /v1beta/models` cached with a 1-hour TTL) and a priority fallback chain. If the configured model is missing or returns `404`/`429`, it automatically selects the best active text Flash model and retries without downtime.
30. **Q: Why did `<img src="/api/documents/page-image/...">` fail with `401 Unauthorized` even when the user was logged in, and how did you fix it?**
    > **A:** Our access JWT lives in JS memory (not a cookie) to prevent CSRF/XSS theft, and native browser `<img>` tags cannot send custom `Authorization: Bearer` headers. We fixed it by fetching the image via authenticated `fetch()`, rendering it via `URL.createObjectURL(blob)`, and revoking the object URL on unmount.
31. **Q: How do you draw yellow highlights directly on a cited PDF page image when sentences wrap across lines?**
    > **A:** We score sentences on the cited page against the generated answer + question, pass the top proof sentence to PyMuPDF (`page.search_for()`), fall back to overlapping 5-word windows if line breaks split the string, draw translucent highlight rects over the matched bounding boxes, and return the highlighted PNG.
32. **Q: Why can a naive token-overlap CRAG verifier falsely mark an LLM refusal as "Verified"?**
    > **A:** Because when an LLM honestly says *"The Employee Leave Policy does not cover billing"*, the entity *"Employee Leave Policy"* exists in the PDF, producing high token overlap. Combining claim verification with refusal-intent detection ensures honest "not found" answers cleanly abstain and hide irrelevant citations.
33. **Q: How do you stop repeating PDF headers and footers (company address, CIN, page numbers) from polluting your RAG chunks?**
    > **A:** During extraction, we inspect the top and bottom margins across all pages of a multi-page PDF. Any short line appearing on ≥60% of pages is classified as boilerplate and stripped prior to chunking and embedding.


### 8.7 Modern Gemini APIs: Interactions API, Decisions API & Token Telemetry (`feat/gemini-interactions-and-decisions`)
- **Interactions API (`POST /v1/interactions`, `store=False`)**:
  - Upgraded `GeminiLLM` from legacy `:generateContent` to Google's modern **Interactions API** (`/v1/interactions`), passing `"store": False` so tenant prompts are never retained on Google's servers, and reading `steps[*]` where `type == "model_output"`.
  - Automatically falls back to `:generateContent` if a specific discovered model is not yet enabled on `/v1/interactions`, and automatically fails over across active models on `404`, `429`, or `5xx` overload spikes.
- **Decisions API (`POST /v1beta/decisions`, `gemini-decision-2`)**:
  - Integrated Google's zero-output-token **Decisions API** directly into `crag_verifier`. Instead of asking a chat LLM to generate verbose JSON, `gemini-decision-2` evaluates a `noul` (yes/no) grounding question over `(Sources + Question + Candidate Answer)` and returns a calibrated probability `P(grounded) ∈ [0, 1]` with **0 output tokens**.
  - If `P(grounded) < 0.45`, CRAG triggers **Calibrated Abstention** automatically; otherwise the score is surfaced inside **`Show how AI found this`** (`Decisions API: gemini-decision-2 · 96%`).
- **Token Usage Telemetry & `count_tokens()` (`:countTokens`)**:
  - Captures `total_input_tokens`, `total_output_tokens`, and `total_tokens` on every turn and displays them in the dark telemetry trace (`Tokens: 482 in / 74 out`).
- **Interview Q&A #34:**
  > **Q:** *Why use the Gemini Decisions API (`gemini-decision-2`) instead of asking a normal chat LLM "Is this answer grounded? Reply JSON"?*
  > **A:** Asking a generative chat model to self-grade costs output tokens, adds latency, and produces poorly calibrated confidence scores. The Decisions API returns a **calibrated probability (`noul` in `[0, 1]`) with zero output tokens** in a single pass, making CRAG verification faster, cheaper, and mathematically calibrated.


### 8.8 Generative UI (GenUI): PDF-to-Chart, Markdown Tables, Export & Voice Q&A
- **PDF-to-Chart (`_extract_chart_from_document_chunks`)**:
  - Previously, `build_chart_spec()` only ran on SQL/Spreadsheet queries. Now, whenever a user asks for a chart/graph/breakdown on **PDF documents**, NexusIQ runs a structured JSON extraction pass over the retrieved PDF chunks and feeds the grounded rows directly into Recharts (`SqlInspectorTable` + `DynamicChart`), unlocking **Chart + Data Table + CSV Download** for unstructured PDFs!
- **Markdown Comparison Tables & One-Click Actions**:
  - `renderSimpleMarkdown()` renders pipe Markdown tables (`| Col A | Col B |`) cleanly in chat.
  - Every AI answer now includes **Copy Answer**, **Download CSV** (for tables/charts), and **Smart Follow-Up Chips** (`Ask next:`) to guide users naturally.
- **Voice-to-Text Mic (`SpeechRecognition`)**:
  - Wired the composer microphone button to the browser's Web Speech API so users can speak questions hands-free with live transcript preview.
- **Interview Q&A #35:**
  > **Q:** *What is Generative UI (GenUI), and how did you implement it in NexusIQ?*
  > **A:** Generative UI means the AI doesn't just return plain text — it emits structured, typed UI specs (`chart_spec`, tables, approval cards, visual citation modals) that the frontend renders as interactive components. In NexusIQ, both SQL queries AND unstructured PDFs can emit a declarative `chart_spec` (`type`, `xKey`, `yKeys`, `data`) that renders an interactive Recharts chart with CSV export.


### 8.9 Hybrid Search (BM25 + Dense RRF) & 100% Live Admin Screens (`feat/hybrid-search-and-live-admin`)
- **True Hybrid Search (`vector_store.py`)**:
  - Added pure-Python **Okapi BM25** (`k1=1.5, b=0.75`) lexical scoring fused with ChromaDB cosine-similarity rankings via **Reciprocal Rank Fusion (RRF, `k=60`)**. Semantic queries (*"doctor note"* → *"medical certificate"*) and exact codes (*"Clause 4.2.1"*, *"PO-2091"*) both rank at the top while strictly preserving `(company_id, is_private, uploaded_by_user_id)` isolation.
- **Live Widget API Keys CRUD (`backend/app/api/routes/api_keys.py`)**:
  - `GET / POST / DELETE /api-keys` (gated by `require_manage_api_keys`): mints high-entropy `nx_live_*` secrets, returns the raw secret **once** for one-click copy, stores only its **SHA-256 hash** in `app_meta.api_keys`, and records every mint/revoke in `audit_logs`.
- **Live Accuracy Checks Telemetry (`backend/app/api/routes/evaluations.py`)**:
  - `GET /evaluations/summary` computes real-time tenant KPIs from PostgreSQL (`total_turns`, `verified_rate_pct`, `abstention_rate_pct`, `sql_queries_run`, `charts_generated`, `route_breakdown`, and `recent_turns`), replacing static demo numbers on `EvaluationsPage.jsx`.
- **Interview Q&A #36 & #37:**
  > **36. Q:** *Why fuse BM25 + Dense Vector Search with RRF (`1 / (60 + rank)`) instead of averaging raw scores?*
  > **A:** Cosine similarity lives in `[0, 1]` while BM25 scores are unbounded (`0` to `20+`). Averaging raw scores lets BM25 dominate unpredictably. RRF uses **rank positions** only, making it scale-invariant, parameter-free, and rock-solid across domains.
  > **37. Q:** *Why hash API keys with SHA-256 instead of encrypting them with Fernet?*
  > **A:** Database connection strings need to be decrypted at runtime (so they use Fernet AES). API keys are only ever *verified* when a client sends `X-API-Key` — so one-way SHA-256 hashing means even a full database + encryption-key breach cannot recover customer API keys.
