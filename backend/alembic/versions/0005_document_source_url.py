"""Add source_url column to documents for web page URL imports and re-import updates.

Revision ID: 0005_document_source_url
Revises: 0004_sprint4_chat_and_memory
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_document_source_url"
down_revision: str | Sequence[str] | None = "0004_sprint4_chat_and_memory"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app_meta"


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("source_url", sa.String(length=2048), nullable=True),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_documents_source_url",
        "documents",
        ["source_url"],
        unique=False,
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_index("ix_documents_source_url", table_name="documents", schema=SCHEMA)
    op.drop_column("documents", "source_url", schema=SCHEMA)
