"""3-Step Clause-Level CRAG & Anti-Hallucination Contract (`crag_evaluator.py`).

Enforces three deterministic verification steps before the Synthesizer streams:
  1. Claim-to-Span Mapping: binds factual/numeric clauses in the candidate answer
     to retrieved document chunks or SQL result rows.
  2. Cross-Chunk Stitching Guard: flags unsupported causal/comparative claims
     that stitch entities across two separate documents/pages without support.
  3. Calibrated Abstention: forces an explicit abstention when verified evidence
     is missing or below the groundedness threshold.
"""

from __future__ import annotations

import re
from typing import Any

ABSTENTION_MESSAGE = "Insufficient verified evidence in your connected sources."

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "your",
        "have",
        "been",
        "were",
        "was",
        "are",
        "has",
        "had",
        "will",
        "would",
        "could",
        "should",
        "about",
        "based",
        "found",
        "according",
        "source",
        "sources",
        "document",
        "documents",
        "query",
        "result",
        "results",
        "total",
        "rows",
        "page",
    }
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")
_CAUSAL_RE = re.compile(
    r"\b(because|caused by|therefore|as a result|due to|leads to|compared to|higher than|lower than)\b",
    re.IGNORECASE,
)
_REFUSAL_RE = re.compile(
    r"\b("
    r"do(?:es)?\s+not\s+(?:contain|include|mention|specify|provide|cover)\s+(?:any\s+)?(?:information|details|rules|procedures|data|records)"
    r"|no\s+(?:information|details|mention|records|data)\s+(?:regarding|about|on|for|found)"
    r"|not\s+(?:mentioned|covered|specified|included|found)\s+in\s+the\s+(?:provided|uploaded|available)"
    r"|cannot\s+(?:find|answer|determine)\s+(?:this|that|any\s+information)"
    r")\b",
    re.IGNORECASE,
)


def _content_tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if len(t) > 2 and t not in _STOPWORDS}


def _split_clauses(text: str) -> list[str]:
    raw_parts = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    return [p.strip() for p in raw_parts if len(p.strip()) >= 8]


def _serialize_sql_rows(rows: list[dict[str, Any]]) -> list[str]:
    serialized: list[str] = []
    for row in rows[:50]:
        parts = [f"{k} {v}" for k, v in row.items() if v is not None]
        serialized.append(" ".join(parts))
    return serialized


def evaluate_groundedness(
    *,
    question: str,
    candidate_answer: str,
    document_chunks: list[dict[str, Any]] | None = None,
    sql_rows: list[dict[str, Any]] | None = None,
    min_score: float = 0.45,
) -> dict[str, Any]:
    """Run the 3-step Clause-Level CRAG verification contract.

    Returns a `CragVerdict`-compatible dict with keys:
      `grounded`, `score`, `claim_spans`, `stitching_flags`, `abstained`, `abstention_reason`.
    """
    chunks = document_chunks or []
    rows = sql_rows or []

    # Fast abstention if neither documents nor SQL returned any evidence
    if not chunks and not rows:
        return {
            "grounded": False,
            "score": 0.0,
            "claim_spans": [],
            "stitching_flags": [],
            "abstained": True,
            "abstention_reason": "No matching documents or spreadsheets were found for this question.",
        }

    # Refusal-aware check: if the LLM itself states the uploaded files do not contain the answer,
    # trigger clean abstention so irrelevant source chips and false 'Verified' badges are suppressed.
    first_sentence = (candidate_answer.strip().split("\n", 1)[0] or "").strip()
    if _REFUSAL_RE.search(first_sentence):
        return {
            "grounded": False,
            "score": 0.0,
            "claim_spans": [],
            "stitching_flags": [],
            "abstained": True,
            "abstention_reason": first_sentence[:280],
        }

    # Check whether the retrieved document chunks actually have lexical relevance to the question
    # (when no SQL rows are present, low-similarity noise chunks must trigger calibrated abstention).
    q_tokens = _content_tokens(question)
    if chunks and not rows and q_tokens:
        best_chunk_overlap = 0.0
        best_chunk_sim = max(float(c.get("score", 0.0)) for c in chunks)
        for ch in chunks:
            ch_tokens = _content_tokens(str(ch.get("text", "")))
            if ch_tokens:
                overlap = len(q_tokens & ch_tokens) / max(len(q_tokens), 1)
                best_chunk_overlap = max(best_chunk_overlap, overlap)
        if best_chunk_overlap < 0.15 and best_chunk_sim < 0.25:
            return {
                "grounded": False,
                "score": round(max(best_chunk_overlap, best_chunk_sim), 4),
                "claim_spans": [],
                "stitching_flags": [],
                "abstained": True,
                "abstention_reason": "Retrieved passages do not contain verified evidence for the question.",
            }

    # Build normalized evidence spans
    evidence_spans: list[dict[str, Any]] = []
    for ch in chunks:
        ch_text = str(ch.get("text", ""))
        evidence_spans.append(
            {
                "source_type": "document",
                "doc_id": ch.get("doc_id"),
                "page": ch.get("page_number") or ch.get("page"),
                "text": ch_text,
                "tokens": _content_tokens(ch_text),
                "numbers": set(_NUMBER_RE.findall(ch_text)),
            }
        )

    for idx, row_text in enumerate(_serialize_sql_rows(rows)):
        evidence_spans.append(
            {
                "source_type": "sql",
                "doc_id": f"sql_row_{idx}",
                "page": idx + 1,
                "text": row_text,
                "tokens": _content_tokens(row_text),
                "numbers": set(_NUMBER_RE.findall(row_text)),
            }
        )

    clauses = _split_clauses(candidate_answer)
    if not clauses:
        return {
            "grounded": False,
            "score": 0.0,
            "claim_spans": [],
            "stitching_flags": [],
            "abstained": True,
            "abstention_reason": "Candidate answer contained no verifiable factual clauses.",
        }

    # Step 1: Claim-to-Span Mapping
    claim_spans: list[dict[str, Any]] = []
    stitching_flags: list[str] = []
    verified_count = 0

    for clause in clauses:
        clause_tokens = _content_tokens(clause)
        clause_numbers = set(_NUMBER_RE.findall(clause))
        best_span: dict[str, Any] | None = None
        best_overlap = 0.0
        matched_doc_ids: set[str] = set()

        for span in evidence_spans:
            token_hits = len(clause_tokens & span["tokens"]) if clause_tokens else 0
            token_ratio = token_hits / max(len(clause_tokens), 1)
            num_hits = len(clause_numbers & span["numbers"]) if clause_numbers else 0
            num_bonus = (0.35 * (num_hits / len(clause_numbers))) if clause_numbers else 0.0
            span_score = min(1.0, token_ratio + num_bonus)

            if span_score >= 0.25 and span.get("doc_id"):
                matched_doc_ids.add(str(span["doc_id"]))

            if span_score > best_overlap:
                best_overlap = span_score
                best_span = span

        # If SQL rows exist and clause summarizes numeric outputs, allow SQL grounding
        is_verified = best_overlap >= 0.25 or (bool(rows) and bool(clause_numbers) and best_overlap >= 0.15)
        if is_verified:
            verified_count += 1

        claim_spans.append(
            {
                "claim": clause,
                "verified": is_verified,
                "score": round(best_overlap, 4),
                "source_type": best_span["source_type"] if best_span else None,
                "doc_id": best_span["doc_id"] if best_span else None,
                "page": best_span["page"] if best_span else None,
            }
        )

        # Step 2: Cross-Chunk Stitching Guard
        if _CAUSAL_RE.search(clause) and len(matched_doc_ids) >= 2:
            # Check if any single document span contains the causal connector + high overlap
            single_span_supports = any(
                _CAUSAL_RE.search(span["text"])
                and (len(clause_tokens & span["tokens"]) / max(len(clause_tokens), 1)) >= 0.4
                for span in evidence_spans
                if span["source_type"] == "document"
            )
            if not single_span_supports and not rows:
                stitching_flags.append(
                    f"Potential unsupported cross-chunk causal claim: '{clause[:120]}'"
                )

    overall_score = round(verified_count / max(len(clauses), 1), 4)
    if stitching_flags:
        overall_score = round(max(0.0, overall_score - 0.35), 4)

    # Step 3: Calibrated Abstention
    abstained = overall_score < min_score or verified_count == 0
    reason = None
    if abstained:
        if stitching_flags:
            reason = stitching_flags[0]
        else:
            reason = (
                "I couldn't find verified information about this in your uploaded documents or connected spreadsheets."
            )

    return {
        "grounded": not abstained,
        "score": overall_score,
        "claim_spans": claim_spans,
        "stitching_flags": stitching_flags,
        "abstained": abstained,
        "abstention_reason": reason,
    }
