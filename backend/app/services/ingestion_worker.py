"""End-to-end async document ingestion pipeline executed by background workers."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import sanitize_error
from app.db.base import utc_now
from app.db.tables import Document, DocumentChunk, DocumentPage, IngestionJob
from app.services.chunker import build_contextual_chunks
from app.services.embeddings import EmbeddingProviderProtocol, get_embedder
from app.services.jobs import update_job_progress
from app.services.page_extractor import extract_pages
from app.services.vector_store import VectorStore, get_vector_store


def process_ingestion_job(
    db: Session,
    job: IngestionJob,
    *,
    vector_store: VectorStore | None = None,
    embedder: EmbeddingProviderProtocol | None = None,
    settings: Settings | None = None,
) -> IngestionJob:
    """Run extraction, P0 contextual chunking, embedding, and ChromaDB upsert for a job."""
    cfg = settings or get_settings()
    store = vector_store or get_vector_store()
    emb = embedder or get_embedder(cfg)

    doc = db.scalar(select(Document).where(Document.doc_id == job.doc_id))
    if doc is None:
        job.status = "failed"
        job.error_message = f"Document '{job.doc_id}' not found."
        db.commit()
        return job

    try:
        doc.status = "processing"
        db.commit()

        file_path = Path(doc.storage_path)
        if not file_path.is_file():
            raise FileNotFoundError(f"Uploaded file missing on disk: {file_path.name}")

        update_job_progress(db, job, progress_pct=20, progress_note="Extracting pages & OCR")
        pages, ocr_status = extract_pages(
            file_path=file_path,
            company_id=doc.company_id,
            doc_id=doc.doc_id,
            settings=cfg,
        )

        # Clean previous pages/chunks so reindexing is 100% idempotent
        update_job_progress(
            db, job, progress_pct=45, progress_note=f"Saving {len(pages)} page boundaries"
        )
        db.execute(delete(DocumentPage).where(DocumentPage.doc_id == doc.doc_id))
        db.execute(delete(DocumentChunk).where(DocumentChunk.doc_id == doc.doc_id))
        for page in pages:
            db.add(
                DocumentPage(
                    doc_id=doc.doc_id,
                    page_number=page.page_number,
                    source_type=page.source_type,
                    section_heading=page.section_heading,
                    text=page.text,
                    image_id=page.image_id,
                )
            )
        db.commit()

        update_job_progress(
            db,
            job,
            progress_pct=65,
            progress_note="Building P0 contextual chunks",
        )
        chunks = build_contextual_chunks(
            pages=pages,
            doc_id=doc.doc_id,
            company_id=doc.company_id,
            filename=doc.filename,
            is_private=doc.is_private,
            uploaded_by_user_id=doc.uploaded_by_user_id,
        )

        update_job_progress(
            db,
            job,
            progress_pct=85,
            progress_note=f"Embedding & indexing {len(chunks)} chunks into ChromaDB",
        )
        store.delete_by_doc_id(doc.doc_id)
        vectors: list[list[float]] = []
        active_model = getattr(emb, "model_name", type(emb).__name__)
        if chunks:
            vectors = emb.embed_texts([c.enriched_text for c in chunks])

        for idx, chunk in enumerate(chunks):
            vec = vectors[idx] if idx < len(vectors) else None
            db.add(
                DocumentChunk(
                    chunk_id=chunk.chunk_id,
                    doc_id=chunk.doc_id,
                    company_id=chunk.company_id,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    section_heading=chunk.section_heading,
                    context_header=chunk.context_header,
                    raw_text=chunk.raw_text,
                    enriched_text=chunk.enriched_text,
                    embedding_json=vec,
                    embedding_model=active_model if vec is not None else None,
                    embedding_dim=len(vec) if vec is not None else None,
                )
            )
        db.commit()

        if chunks:
            store.upsert_chunks(chunks=chunks, embeddings=vectors)

        doc.status = "ready"
        doc.ocr_status = ocr_status
        doc.num_pages = len(pages)
        doc.chunk_count = len(chunks)

        job.status = "completed"
        job.progress_pct = 100
        job.progress_note = f"Indexed {len(pages)} pages / {len(chunks)} contextual chunks"
        job.error_message = None
        job.heartbeat_at = utc_now()
        db.commit()
        db.refresh(job)
        return job

    except Exception as exc:  # noqa: BLE001 — capture any extraction/embedding failure into job row
        db.rollback()
        doc_ref = db.scalar(select(Document).where(Document.doc_id == job.doc_id))
        job_ref = db.scalar(select(IngestionJob).where(IngestionJob.job_id == job.job_id))
        if doc_ref is not None:
            doc_ref.status = "failed"
        if job_ref is not None:
            job_ref.status = "failed"
            job_ref.error_message = sanitize_error(exc)
            job_ref.progress_note = "Ingestion failed"
            job_ref.heartbeat_at = utc_now()
            db.commit()
            db.refresh(job_ref)
            return job_ref
        return job
