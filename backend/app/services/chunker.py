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


def _clean_tail_overlap(text: str, overlap_chars: int) -> str:
    """Take up to `overlap_chars` from the end of `text` without cutting mid-word."""
    if overlap_chars <= 0 or not text:
        return ""
    if len(text) <= overlap_chars:
        return text.strip()
    start = len(text) - overlap_chars
    # If we landed inside a word, advance past the partial word to the next whitespace
    if start > 0 and not text[start - 1].isspace() and not text[start].isspace():
        next_ws = start
        while next_ws < len(text) and not text[next_ws].isspace():
            next_ws += 1
        start = next_ws
    return text[start:].strip()


def split_text_with_overlap(
    text: str,
    *,
    max_chars: int = 1800,
    overlap_chars: int = 250,
) -> list[str]:
    """Split text along paragraph boundaries first, then word-safe character windows."""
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
            # Word-boundary sliding window over a very long paragraph
            start = 0
            n = len(para)
            while start < n:
                end = min(n, start + max_chars)
                if end < n and not para[end].isspace():
                    back = para.rfind(" ", start, end)
                    if back > start + max_chars // 2:
                        end = back
                piece = para[start:end].strip()
                if piece:
                    chunks.append(piece)
                if end >= n:
                    break
                next_start = max(start + 1, end - overlap_chars)
                if next_start > 0 and not para[next_start - 1].isspace() and not para[next_start].isspace():
                    ws = para.find(" ", next_start, end)
                    if ws != -1:
                        next_start = ws + 1
                start = next_start
            continue

        candidate = f"{current}\n\n{para}".strip() if current else para
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            tail = _clean_tail_overlap(current, overlap_chars) if current else ""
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
