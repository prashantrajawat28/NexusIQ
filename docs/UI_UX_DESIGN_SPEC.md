# UI/UX & Figma Design System Specification: NexusIQ
## Screen Architecture, Design Tokens & Component Blueprint

---

## 1. Design Philosophy & Visual Language

**NexusIQ** is built around three core enterprise UX principles:
1. **Trust-Through-Transparency**: Every AI answer exposes *how* it arrived at the conclusion—showing the LangGraph route badge (`BOTH`, `DOCUMENTS`, `DATABASE`), collapsible Reasoning Trace, `sqlglot` verification status, and clickable page-anchored citations.
2. **Progressive Disclosure (Zero-Clutter)**: The primary chat canvas stays calm and focused; heavy technical evidence (SQL queries, raw tables, reasoning steps, page thumbnails) opens smoothly inside inline tabs or drawers on demand.
3. **White-Label & Shadow DOM Readiness**: Every component consumes semantic CSS design tokens (`--primary`, `--surface`, `--border`, `--foreground`), allowing seamless Light/Dark mode switching and zero-clash embedding inside external customer websites.

---

## 2. Design System Tokens (Figma Variables)

### 2.1 Semantic Color Palette

| Token Name | Light Mode Hex | Dark Mode Hex | Usage |
| :--- | :--- | :--- | :--- |
| `--background` | `#F8FAFC` | `#0B0F19` | Root canvas background |
| `--sidebar` | `#FFFFFF` | `#111827` | Left navigation & session history rail |
| `--card` | `#FFFFFF` | `#161E2E` | Message cards, KPI tiles, source cards |
| `--content` | `#F1F5F9` | `#1E293B` | Nested drawers, code blocks, table headers |
| `--border` | `#E2E8F0` | `#2A364F` | 1px subtle dividers & card outlines |
| `--foreground` | `#0F172A` | `#F8FAFC` | Primary headings & body text |
| `--muted-foreground` | `#64748B` | `#94A3B8` | Metadata, timestamps, subtitles |
| `--primary` | `#2563EB` | `#3B82F6` | Primary CTAs, user chat bubbles, active tabs |
| `--success` | `#10B981` | `#34D399` | CRAG verified, connected sources, HITL approved |
| `--warning` | `#F59E0B` | `#FBBF24` | Self-healed SQL retry, HITL pending approval |
| `--danger` | `#EF4444` | `#F87171` | Reconciliation variances, rejected actions, errors |

### 2.2 Typography & Layout Grid
- **Primary Font**: `Inter`, system-ui, sans-serif (Clean SaaS legibility).
- **Monospace Font**: `JetBrains Mono` / `Fira Code` (SQL Inspector, Embed Snippets, API Keys).
- **Scale**:
  - `H1 Page Title`: `18px` (`font-semibold`)
  - `H2 Section Header`: `14px` (`font-semibold`)
  - `Body / Chat Prose`: `14px` (`leading-relaxed`)
  - `Minimum UI Floor`: `12px` (`text-xs` for badges, table cells, timestamps—never smaller for accessibility).
- **Grid & Shell**: `256px` collapsible left sidebar + fluid `max-w-5xl` centered workspace (`24px` outer padding, `16px` card padding, `16px` border radius on primary cards).

---

## 3. Screen-by-Screen Wireframe & Component Specifications

### Screen 1: Agentic Chat Workspace
- **Purpose**: Unified multi-agent conversation, analytics, and action approvals.
- **Layout Regions**:
  1. **Top Status Header**: Active tenant badge, CRAG Faithfulness score pill, and Auto-Language badge.
  2. **Assistant Turn Card**:
     - **Route & Verification Strip**: `Route: BOTH`, `sqlglot AST Verified`, `TTFT` latency, and `[Hide/Show Thinking Trace]` toggle.
     - **Collapsible Reasoning Trace Drawer**: Step-by-step cards (`PII Guard` $\rightarrow$ `Hybrid RRF + Reranker` $\rightarrow$ `Self-Healing SQL` $\rightarrow$ `CRAG Gate` $\rightarrow$ `MCP Gate`) with per-step latency in ms.
     - **Markdown Prose + Inline Citation Chips**: Clicking `[Source 1: filename.pdf • p.14]` opens the **Visual Page Preview Modal** highlighting the extracted OCR paragraph.
     - **Generative UI Analytics Card**: 3-tab switcher (`Bar/Line Chart` | `Data Table` | `Verified SQL`) powered by `chart_spec` SSE events.
     - **HITL Approval Card**: Amber-accented action card showing exact MCP tool & parameters with `[Approve & Execute]`, `[Edit Parameters]`, and `[Reject Action]` buttons.
  3. **Bottom Composer**: `+ File` quick attach, text input, `🎤 Voice` WebRTC toggle, and `Send`.

### Screen 2: Hybrid Document Library & Async Ingestion Queue
- **Purpose**: Manage unstructured knowledge bases and monitor background worker progress.
- **Key Components**:
  - **Upload Toolbar**: `Private (Only Me)` checkbox + drag-and-drop multi-file uploader (`202 Accepted` non-blocking).
  - **Live Ingestion Queue Card**: Shows active `ingestion_jobs` rows (`progress_pct` bar, `progress_note` such as *"Gemini Vision OCR + BM25 Indexing (78%)"*, and worker heartbeat status).
  - **Document Registry Table**: Columns for Filename, Extraction Mode (`Native + Vision`, `Tesseract Local OCR`, `Native DOCX`), Pages/Chunks count, Visibility (`Company-Wide` vs. `Private`), and Enable/Reindex/Delete controls.

### Screen 3: Data Sources, Federated DuckDB & Business Glossary
- **Purpose**: Zero-code onboarding of databases, spreadsheets, REST APIs, and MCP servers.
- **Key Components**:
  - **2x2 Source Grid**: Cards for Read-Only SQL DBs (displaying masked Fernet hint `pg••••••••9a`), DuckDB Parquet spreadsheets (auto-cleaned row count), Declared REST APIs (operation count), and MCP Servers.
  - **Business Glossary (`source_aliases`) Manager**: Inline form mapping domain acronyms (e.g., `"Net ARR"` $\rightarrow$ `gross_arr - churn_discount`) directly into the Text-to-SQL prompt.

### Screen 4: Plug-and-Play Website Widget Studio
- **Purpose**: Live white-label customizer for external website deployment.
- **Split-Pane Layout**:
  - **Left Pane (No-Code Controls)**: Inputs for Bot Name, Welcome Message, Brand Color Swatches, Allowed Agent Scopes (`Docs RAG`, `Declared APIs`, `Public SQL`), and 1-line `<script>` Shadow DOM embed generator with one-click copy.
  - **Right Pane (Live Host Site Sandbox)**: Mock customer storefront showing the floating `<nexusiq-widget>` updating instantaneously as controls change.

### Screen 5: Cross-Source Reconciliation & RAGAS Evaluation Suite
- **Purpose**: Audit PDF-to-SQL discrepancies and track continuous AI quality metrics.
- **Key Components**:
  - **4 KPI Metric Tiles**: `RAGAS Faithfulness`, `Context Precision@6`, `Self-Healed SQL Rate`, and `AST Guard Blocks`.
  - **Reconciliation Diff Table**: Side-by-side comparison of OCR-extracted PDF invoice totals against PostgreSQL `purchase_orders`, flagging positive/negative variances in color-coded badges.

### Screen 6: Multi-Tenant Governance, API Keys & Audit Trail
- **Purpose**: Platform-level isolation (`super_admin`), company user management (`admin`), and security compliance.
- **Key Components**:
  - **Tenant & Origin Panels**: Active `companies`, whitelisted `company_websites`, and SHA-256 `api_keys` with per-minute rate limits.
  - **Immutable Audit Ledger**: Searchable append-only `audit_logs` table recording actor email, action (`widget.config.update`, `hitl.action.approved`, `source.connect`), resource, and timestamp.

---

## 4. Micro-Interactions, SSE States & RBAC Visibility Rules

| State / Event | UI Behavior |
| :--- | :--- |
| `event: stage` | Updates animated pulse pill (`Routing...` $\rightarrow$ `Reranking 25 chunks...` $\rightarrow$ `Self-healing SQL...`). |
| `event: reasoning` | Appends step row to `ReasoningDrawer` in real time without shifting main prose layout. |
| `event: approval_request` | Freezes action spinner and displays `ApprovalCard`; disables duplicate clicks until resolved. |
| **RBAC Role Filtering** | `viewer` sees only Screen 1; `member` sees Screens 1–3; `admin` sees Screens 1–6 (scoped to own `company_id`); `super_admin` sees cross-tenant management in Screen 6. |

---

## 5. Shadow DOM Isolation Specification (External Widget)
- The external embed script mounts `<nexusiq-widget>` using `element.attachShadow({ mode: 'open' })`.
- All widget Tailwind/CSS rules are scoped inside the Shadow Root, guaranteeing that host site global styles (`h1`, `button`, `input`, Bootstrap, or WordPress themes) never distort the chatbot layout, and widget styles never leak onto the host page.
