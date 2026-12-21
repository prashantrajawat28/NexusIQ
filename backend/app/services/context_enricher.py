"""P0 Ingestion-Time Contextual Chunking Header Enricher.

Prepends a concise context header containing document title, active section
heading, and exact page number before embedding and lexical indexing so orphan
numeric or policy chunks retain full provenance (zero extra infrastructure).
"""

from __future__ import annotations


def build_context_header(
    *,
    filename: str,
    section_heading: str,
    page_number: int,
) -> str:
    """Build a concise deterministic context header for a chunk."""
    section = section_heading.strip() or "General"
    return f"[Document: {filename} | Section: {section} | Page {page_number}]"


def enrich_chunk_text(
    *,
    raw_text: str,
    filename: str,
    section_heading: str,
    page_number: int,
) -> tuple[str, str]:
    """Return (context_header, enriched_text) ready for embedding & BM25 indexing."""
    header = build_context_header(
        filename=filename,
        section_heading=section_heading,
        page_number=page_number,
    )
    enriched = f"{header}\n{raw_text.strip()}"
    return header, enriched
