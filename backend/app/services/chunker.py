"""Structure-aware document chunker with overlap and P0 contextual enrichment."""

from __future__ import annotations

from dataclasses import dataclass

from app.services.context_enricher import enrich_chunk_text
from app.services.page_extractor import ExtractedPage


@dataclass(frozen=True)
class PreparedChunk:
    chunk_id: str
    doc_id: str
    company_id: str
    filename: str
    page_number: int
    chunk_index: int
    section_heading: str
    context_header: str
    raw_text: str
    enriched_text: str
    image_id: str | None
    is_private: bool
    uploaded_by_user_id: int | None


def split_text_with_overlap(
    text: str,
    *,
    max_chars: int = 1800,
    overlap_chars: int = 250,
) -> list[str]:
    """Split text along paragraph boundaries first, then character windows with overlap."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        if len(para) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            # Sliding window over a very long paragraph
            step = max(1, max_chars - overlap_chars)
            for start in range(0, len(para), step):
                piece = para[start : start + max_chars].strip()
                if piece:
                    chunks.append(piece)
            continue

        candidate = f"{current}\n\n{para}".strip() if current else para
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            tail = current[-overlap_chars:].strip() if overlap_chars > 0 and current else ""
            current = f"{tail}\n\n{para}".strip() if tail else para

    if current:
        chunks.append(current)
    return chunks


def build_contextual_chunks(
    *,
    pages: list[ExtractedPage],
    doc_id: str,
    company_id: str,
    filename: str,
    is_private: bool,
    uploaded_by_user_id: int | None,
    max_chars: int = 1800,
    overlap_chars: int = 250,
) -> list[PreparedChunk]:
    """Chunk extracted pages and prepend P0 contextual headers to every chunk."""
    prepared: list[PreparedChunk] = []
    global_idx = 0

    for page in pages:
        pieces = split_text_with_overlap(
            page.text,
            max_chars=max_chars,
            overlap_chars=overlap_chars,
        )
        for piece in pieces:
            header, enriched = enrich_chunk_text(
                raw_text=piece,
                filename=filename,
                section_heading=page.section_heading,
                page_number=page.page_number,
            )
            prepared.append(
                PreparedChunk(
                    chunk_id=f"{doc_id}_p{page.page_number}_c{global_idx}",
                    doc_id=doc_id,
                    company_id=company_id,
                    filename=filename,
                    page_number=page.page_number,
                    chunk_index=global_idx,
                    section_heading=page.section_heading,
                    context_header=header,
                    raw_text=piece,
                    enriched_text=enriched,
                    image_id=page.image_id,
                    is_private=is_private,
                    uploaded_by_user_id=uploaded_by_user_id,
                )
            )
            global_idx += 1

    return prepared
