# UI/UX & Figma Design System Specification: NexusIQ
## Screen Architecture, Design Tokens & Component Blueprint

> **Version:** `2.2.0` — Canonical visual tokens are governed by root [DESIGN.md](../DESIGN.md) (`v2.0` Architectural Slate & Dark Telemetry) with Stitch plain-English UX copy, unified tabbed GenUI bar, and visual PDF citation highlighting.

---

## 1. Design Philosophy & Visual Language

**NexusIQ** is built around four core enterprise UX principles:
1. **Trust-Through-Transparency**: Every AI answer exposes *how* it arrived at the conclusion—showing the LangGraph route badge (`BOTH · PARALLEL`, `BOTH · MULTI-HOP`, `DOCUMENTS`, `DATABASE`, `API`), collapsible dark-telemetry Reasoning Trace, `sqlglot` AST verification status, 3-step CRAG status (including explicit **Calibrated Abstention** when evidence is insufficient), and clickable clause-verified page citations.
2. **Architectural Slate & Dark Telemetry (`DESIGN.md` v2.0)**: 90–95% pure neutral slate canvas (`#F8FAFC` ground, `#FFFFFF` cards, `#E2E8F0` `1px` hairlines), `< 3%` royal blue accent (`#2563EB`), zero baby-blue container washes, max 2-box nesting via `1px divide-y` rows, and high-contrast `#0F172A` dark terminal blocks for SQL, traces, SHA-256 keys, and embed snippets.
3. **Progressive Disclosure (Zero-Clutter)**: The primary chat canvas stays calm and viewport-locked; heavy technical evidence (SQL queries, raw tables, reasoning steps, chunk audits, page thumbnails) opens smoothly inside inline tabs or side drawers on demand.
4. **White-Label & Shadow DOM Readiness**: Every component consumes semantic CSS custom properties (`--color-primary`, `--surface-card`, `--border-hairline`, `--ink-primary`), allowing seamless Light/Dark mode switching and zero-clash embedding inside external customer websites.

---

## 2. Design System Tokens (Synced with `DESIGN.md` v2.0)

### 2.1 Semantic Color Palette

| Token Name (`DESIGN.md`) | Light Mode Hex | Dark Telemetry / Dark Mode Hex | Usage |
| :--- | :--- | :--- | :--- |
| `--bg-canvas` | `#F8FAFC` | `#0B0F19` | Root canvas & `240px` left rail ground |
| `--surface-card` | `#FFFFFF` | `#161E2E` | Primary cards, message panes, split workspaces (`8px` radius) |
| `--surface-subtle` | `#F1F5F9` | `#1E293B` | Table headers, hover/active rows, secondary surfaces |
| `--surface-terminal` | `#0F172A` | `#0F172A` | Always-dark telemetry blocks: SQL, traces, AST diffs, embed code, hashes |
| `--border-hairline` | `#E2E8F0` | `#2A364F` | Crisp `1px` card outlines and `divide-y` row separators |
| `--border-strong` | `#CBD5E1` | `#334155` | Input borders, popovers, floating widget outlines |
| `--ink-primary` | `#0F172A` | `#F8FAFC` | Primary headings & body text |
| `--ink-secondary` | `#475569` | `#CBD5E1` | Secondary body copy & descriptions |
| `--ink-muted` | `#64748B` | `#94A3B8` | Metadata, timestamps, subtitles |
| `--color-primary` | `#2563EB` | `#3B82F6` | Primary CTAs, focus rings, `2px` active nav indicator (`< 3%` surface area) |
| `--color-secondary` | `#10B981` | `#34D399` | 3-Step CRAG verified, completed trace icons, HITL approved |
| `--color-tertiary` | `#0EA5E9` | `#38BDF8` | Live SSE stream signal & technical syntax accents |
| `--color-warning` | `#D97706` | `#FBBF24` | Self-healed SQL retry, HITL pending approval, Calibrated Abstention notice |
| `--color-error` | `#DC2626` | `#F87171` | Reconciliation variances, stitching guard blocks, rejected actions |

### 2.2 Typography & Layout Grid
- **Display / Headings Font**: `Hanken Grotesk` (`500`, `600`, `700`) for KPI metrics (`32px`), screen titles (`24px`), split-pane headers (`18px`), and card titles (`15px`).
- **UI / Prose Font**: `Inter` (`400`, `500`, `600`) for chat prose (`16px` / `14px`), table cells (`14px`), labels (`13px`), and column heads (`12px`).
- **Monospace / Telemetry Font**: `JetBrains Mono` (`13px` / `12px`) for SQL Inspector, AST diffs, latencies, chunk IDs, API keys, and embed snippets; enforce `font-variant-numeric: tabular-nums` on all metrics and timestamps.
- **Minimum UI Floor**: Never render visible UI text below `12px` (`13px` preferred for readable metadata). Never place decorative emojis inside enterprise headings, buttons, or badges.
- **Viewport-Locked Desktop Shell**: Fixed `240px` left navigation rail (`#F8FAFC` + `1px solid #E2E8F0` right hairline; active item uses `#FFFFFF` or `#F1F5F9` surface + `2px` `#2563EB` left bar) + `12-column` split-pane workspace (`calc(100vh - 56px)`, `24px` gutter, `24px–32px` margins, `8px` primary card radius, max 2-box nesting depth).

---

## 3. Screen-by-Screen Wireframe & Component Specifications

### Screen 1: Agentic Chat Workspace
- **Purpose**: Unified multi-agent conversation, analytics, temporal memory control, and action approvals.
- **Layout Regions**:
  1. **Top Status Header**: Active tenant badge, 3-Step CRAG Faithfulness pill, Auto-Language badge, and **Personal Memory Drawer** trigger (`GET/DELETE /memories` — hidden on `external_widget`).
  2. **Assistant Turn Card**:
     - **Route, Engine & Verification Strip**: Plain-English knowledge path pill (`RAG · 6 chunks`, `Checked Spreadsheets`, `RAG + SQL`), live AI Engine pill (`Gemini · gemini-3.1-flash-lite` or amber `Offline Fallback` notice with exact failure reason), `Verified · 100%` badge, one-click **`Copy`** button, and `tabular-nums` latency.
     - **Collapsible Dark-Telemetry Reasoning Trace Drawer (`#0F172A`, `Show how AI found this`)**: Top telemetry strip showing `Engine` (`provider · model · api_surface`), `RAG` chunk count, `Tokens` (`in / out`), and `Decisions API` calibrated score (`gemini-decision-2 · 98%`), followed by `1px divide-y` step rows.
     - **Markdown Prose + Styled Tables + Deduplicated Highlighted Citation Chips**: Clicking `[filename.pdf · Page 3]` fetches `/api/documents/page-image/{id}?highlight=...` with Bearer auth (`Blob URL`) and opens the **Visual Page Preview Modal** displaying the matched passage quote strip and translucent yellow PyMuPDF highlight boxes directly over the proof sentences on the PDF page.
     - **Calibrated Abstention Callout (`AbstentionCallout.jsx`)**: When `done.abstained === true`, renders an amber-bordered plain-English notice (*"Not found in your uploaded files"* · `Fact-Check Protection`) with **Upload a Document** and **Connect a Spreadsheet** actions.
     - **Unified Generative UI Response Bar (`SqlInspectorTable.jsx`)**: When a response includes a chart (from SQL OR **PDF-to-Chart**) or tabular data, renders one clean tabbed bar switching between **`Answer`**, **`Chart`** (Recharts bar/line with angled labels so none are hidden), **`Data Table (N)`** + **`CSV`** export, **`Summary`** (KPI cards: Categories/Total, Highest, Lowest), and **`See Query & Formula`** (when SQL ran).
     - **Smart Follow-Up Chips (`Ask next:`)**: 3 clickable contextual follow-up questions below completed answers.
     - **HITL Approval Card**: Amber-accented (`#D97706`) action card showing exact MCP tool & parameters with `[Approve & Execute]`, `[Edit Parameters]`, and `[Reject Action]` buttons.
  3. **Bottom Composer**: `+ File` quick attach, `40px` text input, `40x40` **Web Speech Voice-to-Text Mic** button (pulsing red when listening), and `Send`.

### Screen 2: Hybrid Document Library, Async Ingestion & Chunk Audit
- **Purpose**: Manage unstructured knowledge bases, monitor background worker progress, and audit contextual chunks.
- **Key Components**:
  - **Upload Toolbar**: `Private (Only Me)` checkbox + drag-and-drop multi-file uploader (`202 Accepted` non-blocking).
  - **Live Ingestion Queue Card**: Shows active `ingestion_jobs` rows (`progress_pct` bar, `progress_note` such as *"Layout Block Extraction + Contextual Header Enrichment + BM25 Indexing (78%)"*, and worker heartbeat status).
  - **Document Registry Table**: Flat `1px divide-y` rows with Filename, Extraction Mode (`Layout + Gemini Vision`, `Tesseract Local OCR`, `Native DOCX`), Pages/Chunks count, Visibility (`Company-Wide` vs. `Private`), and Inspect Chunks / Enable / Reindex / Delete controls.
  - **Admin Chunk Preview & Audit Drawer (`ChunkAuditDrawer.jsx`, V2+ P1)**: Powered by `GET /documents/{id}/chunks`; split-pane view showing the rendered `document_pages` thumbnail on the left alongside each chunk's structural `block_type` (`table`, `paragraph`, `heading`), prepended contextual header, and raw chunk boundaries on the right.

### Screen 3: Data Sources, Federated DuckDB, MCP & Business Glossary
- **Purpose**: Zero-code onboarding of databases, spreadsheets, REST APIs, and MCP servers.
- **Key Components**:
  - **2x2 Source Grid**: Cards (`8px` radius, `1px` hairline) for Read-Only SQL DBs (displaying masked Fernet hint `pg••••••••9a`), DuckDB Parquet spreadsheets (auto-cleaned row count), Declared REST APIs (operation count), and **MCP Servers** (Google Drive, Slack, Jira, Notion, GitHub).
  - **Business Glossary (`source_aliases`) Manager**: Inline form mapping domain acronyms (e.g., `"Net ARR"` → `gross_arr - churn_discount`) directly into the Text-to-SQL prompt.

### Screen 4: Plug-and-Play Website Widget Studio & Workplace Channels
- **Purpose**: Live white-label customizer for external website deployment and workplace chat channel bridges.
- **Split-Pane Layout**:
  - **Left Pane (No-Code Controls & Channels)**: Inputs for Bot Name, Welcome Message, Brand Color Swatches (`#2563EB`, `#10B981`, `#0EA5E9`, `#D97706` — no default violet), Allowed Agent Scopes (`Docs RAG`, `Declared APIs`, `Public SQL`), a read-only **VMG Guardrail Badge** confirming persistent memory writes are disabled (`allow_memory_write: false`), `#0F172A` dark-terminal 1-line `<script>` Shadow DOM embed generator with one-click copy, and a **Workplace Channels (V2+ P1)** tab for Slack, MS Teams, and optional serverless Telegram Bot bridge configuration (`POST /external/chat` + `X-API-Key`).
  - **Right Pane (Live Host Site Sandbox)**: Mock customer storefront showing the floating `<nexusiq-widget>` updating instantaneously as controls change (enforcing `44px x 44px` minimum tap targets).

### Screen 5: Cross-Source Reconciliation & Expanded Evaluation Suite
- **Purpose**: Audit PDF-to-SQL discrepancies and track continuous anti-hallucination and episodic memory CI benchmarks.
- **Key Components**:
  - **KPI Metric Strip (`tabular-nums`)**: `RAGAS Faithfulness (>= 0.95)`, `Context Precision@6 (>= 0.85)`, `Abstention & Stitching Guard (>= 95%)`, `LongMemEval 5-Axis Score (>= 90%)`, `Self-Healed SQL Rate`, and `AST Guard Blocks`.
  - **Reconciliation Diff Table**: Side-by-side comparison of OCR-extracted PDF invoice totals against PostgreSQL `purchase_orders`, flagging positive/negative variances in semantic badges (`#059669` / `#DC2626`).

### Screen 6: Multi-Tenant Governance, API Keys & Audit Trail
- **Purpose**: Platform-level isolation (`super_admin`), company user management (`admin`), and security compliance.
- **Key Components**:
  - **Tenant & Origin Panels**: Active `companies`, whitelisted `company_websites`, and `#0F172A` monospace SHA-256 `api_keys` with per-minute rate limits.
  - **Immutable Audit Ledger**: Searchable append-only `audit_logs` table (`1px divide-y` rows) recording actor email, action (`widget.config.update`, `hitl.action.approved`, `memory.revoked`, `source.connect`), resource, and `tabular-nums` timestamp.

---

## 4. Micro-Interactions, SSE States & RBAC Visibility Rules

| State / Event | UI Behavior |
| :--- | :--- |
| `event: stage` | Updates live status pill (`Routing...` → `Multi-hop: extracting PDF rate...` → `Reranking 25 contextual chunks...` → `3-Step CRAG verifying...`). Spinners run **only** while in flight; completed stages switch to static emerald `check_circle`. |
| `event: reasoning` | Appends `1px divide-y` step row to dark-telemetry `ReasoningDrawer` in real time without shifting main prose layout. |
| `event: approval_request` | Freezes action spinner and displays `ApprovalCard`; disables duplicate clicks until resolved via `POST /chat/approve`. |
| `event: done` (`abstained: true`) | Renders `AbstentionCallout.jsx` with `abstention_reason` and disables citation-claim assertions for unverified spans. |
| **RBAC & Memory Visibility** | `viewer` sees Screen 1 (+ own `/memories`); `member` sees Screens 1–3; `admin` sees Screens 1–6 (scoped to own `company_id`); `super_admin` sees cross-tenant management in Screen 6; `external_widget` (`X-API-Key`) sees only the embedded widget and is strictly barred from `/memories` writes. |

---

## 5. Shadow DOM Isolation Specification (External Widget)
- The external embed script mounts `<nexusiq-widget>` using `element.attachShadow({ mode: 'open' })`.
- All widget styles and `DESIGN.md` CSS custom properties are scoped inside the Shadow Root (with `>= 44px x 44px` interactive tap targets and `prefers-reduced-motion` support), guaranteeing that host site global styles (`h1`, `button`, `input`, Bootstrap, or WordPress themes) never distort the chatbot layout, and widget styles never leak onto the host page.
