"""Add persisted embedding_json, embedding_model, and embedding_dim to document_chunks.

Revision ID: 0006_chunk_embeddings
Revises: 0005_document_source_url
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006_chunk_embeddings"
down_revision: str | Sequence[str] | None = "0005_document_source_url"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app_meta"
JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.add_column(
        "document_chunks",
        sa.Column("embedding_json", JSON_TYPE, nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "document_chunks",
        sa.Column("embedding_model", sa.String(length=128), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "document_chunks",
        sa.Column("embedding_dim", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("document_chunks", "embedding_dim", schema=SCHEMA)
    op.drop_column("document_chunks", "embedding_model", schema=SCHEMA)
    op.drop_column("document_chunks", "embedding_json", schema=SCHEMA)
