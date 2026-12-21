# NexusIQ — V2+ Architecture Updates & Competitive Roadmap

> **Status:** **Merged into `v2.1.0`** — All prioritized P0/P1 requirements, non-goals, and architectural updates below have been integrated into [PRD_NEXTGEN_CHATBOT.md](./PRD_NEXTGEN_CHATBOT.md), [SYSTEM_DESIGN_NEXUSIQ.md](./SYSTEM_DESIGN_NEXUSIQ.md), and [UI_UX_DESIGN_SPEC.md](./UI_UX_DESIGN_SPEC.md). Retained as the competitive-positioning and research rationale companion.
>
> **Context:** This document extends [PRD_NEXTGEN_CHATBOT.md](./PRD_NEXTGEN_CHATBOT.md) and [SYSTEM_DESIGN_NEXUSIQ.md](./SYSTEM_DESIGN_NEXUSIQ.md) with 2025–2026 research-backed improvements in RAG, citation grounding, anti-hallucination, episodic memory, and competitive positioning.

---

## 1. Executive Summary

NexusIQ's core differentiation is **unified, zero-trust enterprise intelligence**: combining page-aware Hybrid RAG, AST-guarded Text-to-SQL (DuckDB + read-only ERP SQL), declarative REST/MCP tools, and a 1-line white-label website widget—with a 100% free offline deployment option.

To elevate NexusIQ from a strong V2 specification to 2026 state-of-the-art while closing key gaps against leading platforms (**Onyx**, **RAGFlow**, **Dify**, **AnythingLLM**, **Glean/Dust**, **Wren AI/Vanna**), this document defines targeted upgrades across four areas:

1. **RAG & Adaptive Multi-Hop Retrieval**
2. **Citation Grounding & Anti-Hallucination Guardrails**
3. **Temporal & Governed Episodic Memory**
4. **Competitive Gap Closures & Channel Expansion**

---

## 2. RAG & Adaptive Retrieval Upgrades

### 2.1 Ingestion-Time Contextual Chunking
* **Problem:** Standard chunking strips surrounding context (e.g., a chunk reading *"Net margin fell 4% in Q3"* without the subsidiary name, year, or section title).
* **Update:** In the `ingestion_jobs` async worker, before embedding chunks into ChromaDB/Qdrant (`bge-m3`) and indexing in BM25, prepend a concise 1–2 sentence context header containing the document title, section heading, and page number from `document_pages`.
* **Benefit:** Improves both dense and BM25 recall on financial, legal, and multi-section PDFs with zero new infrastructure (works offline with Ollama or cloud LLMs).

### 2.2 Layout-Aware PDF & Table Parsing
* **Competitive Gap:** Platforms like **RAGFlow** (via DeepDoc) outperform basic extractors on multi-column PDFs, nested financial tables, and scanned forms.
* **Update:** Upgrade the `PyMuPDF` + OCR pipeline to preserve structural layout blocks (tables, multi-column reading order, headers/footers, and figure captions) before chunking, and expose a lightweight **chunk preview/audit view** in the admin UI linked to `document_pages` thumbnails.

### 2.3 Sequential Multi-Hop Execution for `"BOTH"` Queries
* **Research Inspiration:** *DeepRAG* (step-by-step retrieval as a decision process).
* **Update:** Currently, the `"both"` route executes `DocAgent` and `SQLAgent` in parallel. Add conditional **sequential handoff** in LangGraph for dependent queries (e.g., *"Find the late-delivery penalty rate in the vendor PDF, then calculate total penalties from ERP SQL"*), allowing `DocAgent` output to parameterize `SQLAgent`.

---

## 3. Citation Grounding & Anti-Hallucination Upgrades

Recent 2026 RAG audits show that **attaching a citation link does not guarantee a claim is grounded**—models still suffer from *context skipping* (falling back to parametric memory) and *cross-chunk stitching* (combining two separate true facts into a false causal claim).

### 3.1 Clause-Level Citation Contracts & Cross-Chunk Checks
* **Update to CRAG & `anchor_detector`:** Upgrade the V2 CRAG node from a coarse pass/fail check into three explicit verification steps before the Synthesizer streams:
  1. **Claim-to-Span Mapping:** Every factual or numeric assertion must map to a retrieved chunk span or SQL result row; unmapped claims are stripped or flagged.
  2. **Cross-Chunk Stitching Guard:** Detect when the draft answer asserts a causal or comparative link across two separate documents/pages that is not supported by either source.
  3. **Calibrated Abstention:** If retrieval confidence remains below threshold after `handoff` fallback, force an explicit abstention response (*"Insufficient verified evidence in your connected sources"*) rather than allowing the LLM to fill gaps.

### 3.2 Expanded Anti-Hallucination Evaluation (CI)
* Retain **RAGAS** targets (`Faithfulness >= 0.95`, `Context Precision@6 >= 0.85`).
* Add explicit CI test cases for **abstention accuracy** (queries whose answers do *not* exist in uploaded documents) and **cross-chunk stitching traps**.

---

## 4. Long-Term & Episodic Memory Upgrades

### 4.1 Temporal Versioning for Episodic Memory
* **Research Inspiration:** *Zep* (temporal knowledge graphs) and *Reflective Memory Management*.
* **Update:** When implementing V2 **Long-Term Episodic Memory** in PostgreSQL (`app_meta`) for user KPI definitions and preferences, store temporal metadata instead of flat overwrite-blind entries:
  * `valid_from` (timestamp)
  * `valid_to` (nullable timestamp)
  * `superseded_by` (nullable memory ID)
  * `source_session_id`
* **Benefit:** When a user updates a rule (e.g., *"From now on, calculate churn excluding trial accounts"*), the old definition is marked superseded rather than conflicting with the new rule during retrieval.
* **Periodic Consolidation:** Run a lightweight background reflection job to merge duplicates and prune contradictory or stale memories.

### 4.2 Memory Security & Poisoning Guardrails
* **Research Inspiration:** *Verifiable Memory Governance (VMG)* for persistent agent memory.
* **Update:**
  * Strictly scope all episodic memories by `(company_id, user_id)`.
  * Run **Microsoft Presidio** PII scrubbing before persisting any extracted memory.
  * **Block `external_widget` (`X-API-Key`)** public visitors from writing to persistent tenant or user memory.

### 4.3 Memory Benchmarking (`LongMemEval`-Style Suite)
* Add a multi-session evaluation suite modeled on **LongMemEval** covering five axes: information extraction, multi-session reasoning, temporal updates, knowledge overrides, and abstention.

---

## 5. Competitive Positioning & Strategic Roadmap

### 5.1 Where NexusIQ Stands Today
| Capability | Leading Competitors | NexusIQ Position |
| :--- | :--- | :--- |
| **Unified RAG + SQL + Reconciliation** | Fragmented (Onyx/Glean/RAGFlow = RAG; Wren AI/Vanna = SQL) | **Core Differentiator** — single LangGraph pipeline with `sqlglot` AST guardrails + PDF-vs-SQL diffing |
| **Zero-Trust & Offline Privacy** | AnythingLLM (local), Glean (enterprise VPC) | **Strong** — 3-store isolation, Presidio PII scrub, 100% free offline stack (Ollama + ChromaDB + DuckDB) |
| **White-Label Website Embed** | Dify (API/embed) | **Strong** — 1-line `<nexusiq-widget>` Shadow DOM + remote no-code theming |
| **SaaS Connectors & Source ACLs** | **Onyx (50+ connectors)**, **Glean** | **Gap** — manual uploads & declared REST ops today; V2 MCP closes this |
| **Complex PDF/Table Parsing** | **RAGFlow (DeepDoc)** | **Gap** — needs layout-aware block/table extraction & chunk auditor UI |
| **Workplace Chat Channels** | **Glean, Onyx, Wren AI** (Slack/Teams) | **Gap** — Web App, Widget, and WebRTC Voice today; Slack/Teams needed |
| **Formal BI Semantic Layer** | **Wren AI (MDL)** | **Lighter** — `source_aliases` + `rapidfuzz` works well; can expand if needed |

### 5.2 What We Will Adopt vs. Skip

#### Adopt (Prioritized)
1. **P0 — Quick Wins (Zero New Infra):**
   * Contextual chunking headers in `ingestion_jobs`.
   * CRAG claim-to-span check + calibrated abstention.
   * Temporal fields (`valid_from`, `valid_to`, `superseded_by`) + `external_widget` write-block on V2 Episodic Memory.
   * Sequential `"both"` routing in LangGraph for dependent Doc $\rightarrow$ SQL queries.
2. **P1 — Medium-Term V2+ Enhancements:**
   * Layout-aware PDF/table extraction + admin chunk inspection UI.
   * **MCP Connectors** (Google Drive, Slack, Jira, Notion, GitHub) as planned in V2.
   * **Workplace Channels:** Native Slack / Microsoft Teams integration, plus an optional zero-cost **Telegram Bot bridge** (e.g., via Telegram Serverless forwarding to `POST /external/chat` with `X-API-Key`).
   * `LongMemEval`-style CI tests alongside RAGAS.

#### Explicitly Skip (Low ROI / High Risk Right Now)
* **Heavy GraphRAG-First Pipelines:** Unnecessary overhead when structured relationships already live in DuckDB / read-only SQL and unstructured search is handled by Hybrid BM25 + `bge-m3` + `bge-reranker-large`.
* **Decentralized GPU Clouds (e.g., Telegram Cocoon):** Introduces latency, compliance, and data-residency risk for enterprise documents when NexusIQ already supports local **Ollama** and standard enterprise cloud LLM adapters.
