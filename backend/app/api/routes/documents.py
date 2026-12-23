"""Document Library, Async Ingestion Queue (`202 Accepted`), Chunk Audit & RAG Search."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.schemas import (
    DocumentChunkPublic,
    DocumentImportUrlRequest,
    DocumentPublic,
    DocumentSearchHit,
    DocumentSearchRequest,
    DocumentSearchResponse,
    DocumentStatusUpdate,
    DocumentUploadResponse,
    IngestionJobPublic,
)
from app.core.config import get_settings
from app.core.permissions import (
    require_chat,
    require_manage_documents,
    require_view_documents,
)
from app.core.rate_limit import enforce_rate_limit
from app.db.base import utc_now
from app.db.session import get_db, get_session_factory
from app.db.tables import Document, DocumentChunk, DocumentPage, IngestionJob, User
from app.services.audit import extract_client_ip, record_audit_event
from app.services.embeddings import get_embedder
from app.services.ingestion_worker import process_ingestion_job
from app.services.jobs import claim_next_job, enqueue_ingestion_job
from app.services.page_highlighter import render_highlighted_page_png
from app.services.storage import (
    delete_document_files,
    read_upload_limited,
    resolve_page_image_path,
    sanitize_filename,
    save_uploaded_file,
)
from app.services.url_importer import URLImportError, fetch_and_extract_url
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/documents", tags=["documents"])

_ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown"}


def _run_inline_worker_once() -> None:
    """Process one queued ingestion job via SKIP LOCKED (enables single-dyno Render Free Tier)."""
    factory = get_session_factory()
    with factory() as db:
        job = claim_next_job(db, worker_id="web-inline-worker")
        if job is not None:
            process_ingestion_job(db, job)


def _visible_doc_filter(actor: User):
    return (
        Document.company_id == actor.company_id,
        or_(
            Document.is_private.is_(False),
            Document.uploaded_by_user_id == actor.id,
        ),
    )


def _get_scoped_document(db: Session, actor: User, doc_id: str) -> Document:
    doc = db.scalar(select(Document).where(Document.doc_id == doc_id, *_visible_doc_filter(actor)))
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return doc


def _enforce_public_publish_permission(actor: User, is_private: bool) -> None:
    """Only admin/super_admin may publish company-wide public content visible to website widgets."""
    if not is_private and actor.role not in {"admin", "super_admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can publish public company-wide content. Set is_private=true to upload privately.",
        )


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    is_private: bool = Form(default=False),
    actor: User = Depends(require_manage_documents),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse:
    """Accept PDF/DOCX/TXT/MD upload and queue an async ingestion job (`202 Accepted`)."""
    _enforce_public_publish_permission(actor, is_private)
    settings = get_settings()
    if settings.app_env != "test":
        enforce_rate_limit(bucket=f"upload:user:{actor.id}", limit_per_minute=20)
    raw_name = file.filename or "document.txt"
    safe_name = sanitize_filename(raw_name)
    suffix = Path(safe_name).suffix.lower()

    if suffix not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{suffix}'. Allowed: PDF, DOCX, TXT, MD.",
        )

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    content = await read_upload_limited(
        file, max_bytes=max_bytes, max_mb_label=settings.max_upload_size_mb
    )
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty."
        )

    doc_id = f"doc_{uuid.uuid4().hex[:16]}"
    saved_path = save_uploaded_file(
        company_id=actor.company_id,
        doc_id=doc_id,
        filename=safe_name,
        content=content,
        settings=settings,
    )

    doc = Document(
        company_id=actor.company_id,
        doc_id=doc_id,
        filename=safe_name,
        content_type=file.content_type or "application/octet-stream",
        file_size_bytes=len(content),
        storage_path=str(saved_path),
        status="queued",
        is_private=is_private,
        uploaded_by_user_id=actor.id,
        ocr_status="none",
        num_pages=0,
        chunk_count=0,
    )
    db.add(doc)
    db.flush()

    job = enqueue_ingestion_job(
        db,
        company_id=actor.company_id,
        doc_id=doc_id,
        note="Queued for async extraction & contextual chunking",
        commit=False,
    )
    record_audit_event(
        db,
        company_id=actor.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="document.upload",
        resource_type="document",
        resource_id=doc_id,
        details={"filename": safe_name, "is_private": is_private, "job_id": job.job_id},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    if settings.app_env == "production":
        background_tasks.add_task(_run_inline_worker_once)

    return DocumentUploadResponse(
        doc_id=doc_id,
        job_id=job.job_id,
        filename=safe_name,
        status=doc.status,
        is_private=doc.is_private,
    )


@router.post(
    "/import-url",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def import_document_from_url(
    payload: DocumentImportUrlRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    actor: User = Depends(require_manage_documents),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse:
    """SSRF-hardened web page import. Re-importing the same URL replaces its old chunks."""
    _enforce_public_publish_permission(actor, payload.is_private)
    settings = get_settings()
    if settings.app_env != "test":
        enforce_rate_limit(bucket=f"import_url:user:{actor.id}", limit_per_minute=20)
    try:
        page = fetch_and_extract_url(payload.url)
    except URLImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    raw_title = page.title.strip() or "Web Page"
    safe_base = sanitize_filename(raw_title[:120])
    safe_name = safe_base if safe_base.lower().endswith(".md") else f"{safe_base}.md"
    content_bytes = page.markdown_content.encode("utf-8")

    # Scope re-import lookup strictly so a private import can NEVER overwrite or privatize a public page
    if payload.is_private:
        existing = db.scalar(
            select(Document).where(
                Document.company_id == actor.company_id,
                Document.source_url == page.source_url,
                Document.is_private.is_(True),
                Document.uploaded_by_user_id == actor.id,
            )
        )
    else:
        existing = db.scalar(
            select(Document).where(
                Document.company_id == actor.company_id,
                Document.source_url == page.source_url,
                Document.is_private.is_(False),
            )
        )
    replaced_existing = existing is not None

    if existing is not None:
        doc_id = existing.doc_id
        saved_path = save_uploaded_file(
            company_id=actor.company_id,
            doc_id=doc_id,
            filename=safe_name,
            content=content_bytes,
            settings=settings,
        )
        existing.filename = safe_name
        existing.content_type = "text/markdown"
        existing.file_size_bytes = len(content_bytes)
        existing.storage_path = str(saved_path)
        existing.status = "queued"
        existing.is_private = payload.is_private
        existing.updated_at = utc_now()
        get_vector_store().delete_by_doc_id(doc_id)
        doc = existing
    else:
        doc_id = f"doc_{uuid.uuid4().hex[:16]}"
        saved_path = save_uploaded_file(
            company_id=actor.company_id,
            doc_id=doc_id,
            filename=safe_name,
            content=content_bytes,
            settings=settings,
        )
        doc = Document(
            company_id=actor.company_id,
            doc_id=doc_id,
            filename=safe_name,
            source_url=page.source_url,
            content_type="text/markdown",
            file_size_bytes=len(content_bytes),
            storage_path=str(saved_path),
            status="queued",
            is_private=payload.is_private,
            uploaded_by_user_id=actor.id,
            ocr_status="none",
            num_pages=0,
            chunk_count=0,
        )
        db.add(doc)
        db.flush()

    job = enqueue_ingestion_job(
        db,
        company_id=actor.company_id,
        doc_id=doc_id,
        note=(
            f"Re-importing web page ({page.source_url})"
            if replaced_existing
            else f"Importing web page ({page.source_url})"
        ),
        commit=False,
    )
    record_audit_event(
        db,
        company_id=actor.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="document.url_reimported" if replaced_existing else "document.url_imported",
        resource_type="document",
        resource_id=doc_id,
        details={
            "filename": safe_name,
            "source_url": page.source_url,
            "is_private": payload.is_private,
            "job_id": job.job_id,
            "replaced_existing": replaced_existing,
        },
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    if settings.app_env == "production":
        background_tasks.add_task(_run_inline_worker_once)

    return DocumentUploadResponse(
        doc_id=doc_id,
        job_id=job.job_id,
        filename=safe_name,
        source_url=page.source_url,
        status=doc.status,
        is_private=doc.is_private,
        replaced_existing=replaced_existing,
    )


@router.get("", response_model=list[DocumentPublic])
def list_documents(
    actor: User = Depends(require_view_documents),
    db: Session = Depends(get_db),
) -> list[Document]:
    """List company documents visible to the actor (respecting `is_private`)."""
    stmt = (
        select(Document)
        .where(*_visible_doc_filter(actor))
        .order_by(Document.created_at.desc(), Document.id.desc())
    )
    return list(db.scalars(stmt).all())


@router.get("/jobs", response_model=list[IngestionJobPublic])
def list_ingestion_jobs(
    actor: User = Depends(require_view_documents),
    db: Session = Depends(get_db),
) -> list[IngestionJob]:
    """Monitor tenant ingestion queue rows visible to the actor (respects private ownership)."""
    stmt = (
        select(IngestionJob)
        .join(Document, Document.doc_id == IngestionJob.doc_id)
        .where(IngestionJob.company_id == actor.company_id, *_visible_doc_filter(actor))
        .order_by(IngestionJob.created_at.desc(), IngestionJob.id.desc())
        .limit(100)
    )
    return list(db.scalars(stmt).all())


@router.get("/jobs/{job_id}", response_model=IngestionJobPublic)
def get_ingestion_job(
    job_id: str,
    actor: User = Depends(require_view_documents),
    db: Session = Depends(get_db),
) -> IngestionJob:
    job = db.scalar(
        select(IngestionJob)
        .join(Document, Document.doc_id == IngestionJob.doc_id)
        .where(
            IngestionJob.job_id == job_id,
            IngestionJob.company_id == actor.company_id,
            *_visible_doc_filter(actor),
        )
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return job


@router.post("/jobs/{job_id}/retry", response_model=IngestionJobPublic)
def retry_ingestion_job(
    job_id: str,
    background_tasks: BackgroundTasks,
    actor: User = Depends(require_manage_documents),
    db: Session = Depends(get_db),
) -> IngestionJob:
    """Re-queue a failed ingestion job (respects private ownership & public admin permissions)."""
    row = db.execute(
        select(IngestionJob, Document)
        .join(Document, Document.doc_id == IngestionJob.doc_id)
        .where(
            IngestionJob.job_id == job_id,
            IngestionJob.company_id == actor.company_id,
            *_visible_doc_filter(actor),
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    job, doc = row
    _enforce_public_publish_permission(actor, doc.is_private)
    if job.status not in {"failed", "cancelled"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot retry job in status '{job.status}'.",
        )
    job.status = "queued"
    job.progress_pct = 0
    job.progress_note = "Manually re-queued for retry"
    job.error_message = None
    job.locked_by = None
    job.heartbeat_at = None
    db.commit()
    db.refresh(job)
    if get_settings().app_env == "production":
        background_tasks.add_task(_run_inline_worker_once)
    return job


@router.delete("/jobs/{job_id}", response_model=IngestionJobPublic)
def cancel_ingestion_job(
    job_id: str,
    actor: User = Depends(require_manage_documents),
    db: Session = Depends(get_db),
) -> IngestionJob:
    """Cancel a queued job before a worker claims it (respects private ownership & public permissions)."""
    row = db.execute(
        select(IngestionJob, Document)
        .join(Document, Document.doc_id == IngestionJob.doc_id)
        .where(
            IngestionJob.job_id == job_id,
            IngestionJob.company_id == actor.company_id,
            *_visible_doc_filter(actor),
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    job, doc = row
    _enforce_public_publish_permission(actor, doc.is_private)
    if job.status != "queued":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only queued jobs can be cancelled (current status: '{job.status}').",
        )
    job.status = "cancelled"
    job.progress_note = "Cancelled by user"
    db.commit()
    db.refresh(job)
    return job


@router.get("/page-image/{image_id}")
def get_page_image(
    image_id: str,
    highlight: str | None = Query(default=None, max_length=600),
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> Response:
    """Serve a tenant-verified PDF page PNG, optionally highlighting the cited answer span."""
    filters = [
        DocumentPage.image_id == image_id,
        *_visible_doc_filter(actor),
    ]
    if actor.role == "viewer":
        filters.append(Document.status == "ready")
    row = db.execute(
        select(DocumentPage, Document)
        .join(Document, Document.doc_id == DocumentPage.doc_id)
        .where(*filters)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page image not found.")

    page, doc = row
    if highlight and highlight.strip() and doc.storage_path:
        rendered = render_highlighted_page_png(
            pdf_path=Path(doc.storage_path),
            page_number=page.page_number,
            highlight_text=highlight.strip(),
        )
        if rendered is not None:
            png_bytes, match_count = rendered
            return Response(
                content=png_bytes,
                media_type="image/png",
                headers={
                    "X-Highlight-Matches": str(match_count),
                    "Cache-Control": "no-store",
                },
            )

    img_path = resolve_page_image_path(company_id=actor.company_id, image_id=image_id)
    if img_path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page image missing.")
    return FileResponse(path=img_path, media_type="image/png")


@router.get("/{doc_id}/chunks", response_model=list[DocumentChunkPublic])
def list_document_chunks(
    doc_id: str,
    actor: User = Depends(require_view_documents),
    db: Session = Depends(get_db),
) -> list[DocumentChunkPublic]:
    """Admin Chunk Audit View (P1): inspect P0 contextual headers, chunks & page image IDs."""
    doc = _get_scoped_document(db, actor, doc_id)
    page_images = {
        p.page_number: p.image_id
        for p in db.scalars(select(DocumentPage).where(DocumentPage.doc_id == doc.doc_id)).all()
    }
    chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.doc_id == doc.doc_id)
            .order_by(DocumentChunk.chunk_index.asc())
        ).all()
    )
    return [
        DocumentChunkPublic(
            chunk_id=c.chunk_id,
            doc_id=c.doc_id,
            page_number=c.page_number,
            chunk_index=c.chunk_index,
            section_heading=c.section_heading,
            context_header=c.context_header,
            raw_text=c.raw_text,
            image_id=page_images.get(c.page_number),
        )
        for c in chunks
    ]


@router.patch("/{doc_id}/status", response_model=DocumentPublic)
def update_document_status(
    doc_id: str,
    payload: DocumentStatusUpdate,
    request: Request,
    actor: User = Depends(require_manage_documents),
    db: Session = Depends(get_db),
) -> Document:
    """Enable (`ready`) or disable (`disabled`) a document from RAG retrieval."""
    doc = _get_scoped_document(db, actor, doc_id)
    _enforce_public_publish_permission(actor, doc.is_private)
    doc.status = payload.status
    record_audit_event(
        db,
        company_id=actor.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="document.status.update",
        resource_type="document",
        resource_id=doc.doc_id,
        details={"status": payload.status},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(doc)
    return doc


@router.post(
    "/{doc_id}/reindex",
    response_model=IngestionJobPublic,
    status_code=status.HTTP_202_ACCEPTED,
)
def reindex_document(
    doc_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    actor: User = Depends(require_manage_documents),
    db: Session = Depends(get_db),
) -> IngestionJob:
    """Queue a fresh ingestion job to re-extract and re-embed a document."""
    doc = _get_scoped_document(db, actor, doc_id)
    _enforce_public_publish_permission(actor, doc.is_private)
    doc.status = "queued"
    job = enqueue_ingestion_job(
        db,
        company_id=actor.company_id,
        doc_id=doc.doc_id,
        note="Queued for reindexing",
        commit=False,
    )
    record_audit_event(
        db,
        company_id=actor.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="document.reindex",
        resource_type="document",
        resource_id=doc.doc_id,
        details={"job_id": job.job_id},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(job)
    if get_settings().app_env == "production":
        background_tasks.add_task(_run_inline_worker_once)
    return job


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    doc_id: str,
    request: Request,
    actor: User = Depends(require_manage_documents),
    db: Session = Depends(get_db),
) -> None:
    """Atomically purge document from PostgreSQL, ChromaDB vector store, and local disk."""
    doc = _get_scoped_document(db, actor, doc_id)
    _enforce_public_publish_permission(actor, doc.is_private)
    image_ids = [
        p.image_id
        for p in db.scalars(select(DocumentPage).where(DocumentPage.doc_id == doc.doc_id)).all()
        if p.image_id
    ]

    get_vector_store().delete_by_doc_id(doc.doc_id)
    delete_document_files(company_id=doc.company_id, doc_id=doc.doc_id, image_ids=image_ids)
    db.delete(doc)

    record_audit_event(
        db,
        company_id=actor.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="document.delete",
        resource_type="document",
        resource_id=doc_id,
        details={"filename": doc.filename},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()


@router.post("/search", response_model=DocumentSearchResponse)
def search_documents(
    payload: DocumentSearchRequest,
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> DocumentSearchResponse:
    """Semantic search over active contextual chunks with strict tenant & privacy isolation."""
    # Only allow retrieval from documents whose status is currently 'ready' (respects disable toggle)
    ready_doc_ids = list(
        db.scalars(
            select(Document.doc_id).where(
                Document.status == "ready",
                *_visible_doc_filter(actor),
            )
        ).all()
    )

    if not ready_doc_ids:
        return DocumentSearchResponse(query=payload.query, total_hits=0, hits=[])

    embedder = get_embedder()
    query_vec = embedder.embed_query(payload.query)
    hits = get_vector_store().query_chunks(
        query_embedding=query_vec,
        company_id=actor.company_id,
        user_id=actor.id,
        top_k=payload.top_k,
        allowed_doc_ids=ready_doc_ids,
        query_text=payload.query,
    )
    return DocumentSearchResponse(
        query=payload.query,
        total_hits=len(hits),
        hits=[
            DocumentSearchHit(
                chunk_id=h.chunk_id,
                doc_id=h.doc_id,
                filename=h.filename,
                page_number=h.page_number,
                section_heading=h.section_heading,
                context_header=h.context_header,
                text=h.text,
                image_id=h.image_id,
                score=h.score,
            )
            for h in hits
        ],
    )
