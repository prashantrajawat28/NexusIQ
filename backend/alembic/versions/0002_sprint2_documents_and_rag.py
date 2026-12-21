"""Sprint 2 Document Ingestion, Page Map, Contextual Chunks & Async Job Queue.

Revision ID: 0002_sprint2_documents_and_rag
Revises: 0001_sprint1_control_plane
Create Date: 2026-12-21
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_sprint2_documents_and_rag"
down_revision: str | Sequence[str] | None = "0001_sprint1_control_plane"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app_meta"


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("doc_id", sa.String(length=64), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column(
            "content_type",
            sa.String(length=120),
            nullable=False,
            server_default="application/octet-stream",
        ),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("storage_path", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("is_private", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("uploaded_by_user_id", sa.Integer(), nullable=True),
        sa.Column("ocr_status", sa.String(length=32), nullable=False, server_default="none"),
        sa.Column("num_pages", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            [f"{SCHEMA}.companies.company_id"],
            name="fk_documents_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"],
            [f"{SCHEMA}.users.id"],
            name="fk_documents_uploaded_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_documents"),
        sa.UniqueConstraint("doc_id", name="uq_documents_doc_id"),
        schema=SCHEMA,
    )
    op.create_index("ix_app_meta_documents_company_id", "documents", ["company_id"], schema=SCHEMA)
    op.create_index(
        "ix_app_meta_documents_uploaded_by_user_id",
        "documents",
        ["uploaded_by_user_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_documents_company_status", "documents", ["company_id", "status"], schema=SCHEMA
    )

    op.create_table(
        "document_pages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("doc_id", sa.String(length=64), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False, server_default="native"),
        sa.Column("section_heading", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("text", sa.Text(), nullable=False, server_default=""),
        sa.Column("image_id", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["doc_id"],
            [f"{SCHEMA}.documents.doc_id"],
            name="fk_document_pages_doc_id_documents",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_document_pages"),
        sa.UniqueConstraint("doc_id", "page_number", name="uq_document_pages_doc_page"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_app_meta_document_pages_doc_id", "document_pages", ["doc_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_app_meta_document_pages_image_id", "document_pages", ["image_id"], schema=SCHEMA
    )

    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("chunk_id", sa.String(length=96), nullable=False),
        sa.Column("doc_id", sa.String(length=64), nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("section_heading", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("context_header", sa.Text(), nullable=False, server_default=""),
        sa.Column("raw_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("enriched_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["doc_id"],
            [f"{SCHEMA}.documents.doc_id"],
            name="fk_document_chunks_doc_id_documents",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_document_chunks"),
        sa.UniqueConstraint("chunk_id", name="uq_document_chunks_chunk_id"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_app_meta_document_chunks_doc_id", "document_chunks", ["doc_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_app_meta_document_chunks_company_id", "document_chunks", ["company_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_document_chunks_doc_page", "document_chunks", ["doc_id", "page_number"], schema=SCHEMA
    )

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("job_id", sa.String(length=64), nullable=False),
        sa.Column("doc_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("progress_pct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("progress_note", sa.String(length=255), nullable=False, server_default="Queued"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_by", sa.String(length=128), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            [f"{SCHEMA}.companies.company_id"],
            name="fk_ingestion_jobs_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["doc_id"],
            [f"{SCHEMA}.documents.doc_id"],
            name="fk_ingestion_jobs_doc_id_documents",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ingestion_jobs"),
        sa.UniqueConstraint("job_id", name="uq_ingestion_jobs_job_id"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_app_meta_ingestion_jobs_company_id", "ingestion_jobs", ["company_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_app_meta_ingestion_jobs_doc_id", "ingestion_jobs", ["doc_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_ingestion_jobs_status_created", "ingestion_jobs", ["status", "created_at"], schema=SCHEMA
    )


def downgrade() -> None:
    op.drop_table("ingestion_jobs", schema=SCHEMA)
    op.drop_table("document_chunks", schema=SCHEMA)
    op.drop_table("document_pages", schema=SCHEMA)
    op.drop_table("documents", schema=SCHEMA)
