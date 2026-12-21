"""Sprint 3 Data Sources, Encrypted Credentials, Parquet Datasets & Business Glossary.

Revision ID: 0003_sprint3_data_sources
Revises: 0002_sprint2_documents_and_rag
Create Date: 2026-12-21
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_sprint3_data_sources"
down_revision: str | Sequence[str] | None = "0002_sprint2_documents_and_rag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app_meta"
JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "data_sources",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("config", JSON_TYPE, nullable=False),
        sa.Column("discovered_schema", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            [f"{SCHEMA}.companies.company_id"],
            name="fk_data_sources_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_data_sources"),
        sa.UniqueConstraint("source_id", name="uq_data_sources_source_id"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_app_meta_data_sources_company_id", "data_sources", ["company_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_data_sources_company_type", "data_sources", ["company_id", "source_type"], schema=SCHEMA
    )

    op.create_table(
        "source_credentials",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column(
            "auth_type", sa.String(length=32), nullable=False, server_default="connection_url"
        ),
        sa.Column("scheme", sa.String(length=32), nullable=False, server_default="fernet_v1"),
        sa.Column("secret", sa.Text(), nullable=False),
        sa.Column("hint", sa.String(length=64), nullable=False, server_default="••••••••"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_id"],
            [f"{SCHEMA}.data_sources.source_id"],
            name="fk_source_credentials_source_id_data_sources",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_source_credentials"),
        sa.UniqueConstraint("source_id", name="uq_source_credentials_source_id"),
        schema=SCHEMA,
    )

    op.create_table(
        "tabular_datasets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("dataset_id", sa.String(length=64), nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("table_name", sa.String(length=128), nullable=False),
        sa.Column("original_sheet", sa.String(length=128), nullable=False, server_default="Sheet1"),
        sa.Column("parquet_path", sa.String(length=512), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("columns", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            [f"{SCHEMA}.companies.company_id"],
            name="fk_tabular_datasets_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            [f"{SCHEMA}.data_sources.source_id"],
            name="fk_tabular_datasets_source_id_data_sources",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tabular_datasets"),
        sa.UniqueConstraint("dataset_id", name="uq_tabular_datasets_dataset_id"),
        sa.UniqueConstraint(
            "company_id", "table_name", name="uq_tabular_datasets_company_table"
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_app_meta_tabular_datasets_company_id",
        "tabular_datasets",
        ["company_id"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_app_meta_tabular_datasets_source_id",
        "tabular_datasets",
        ["source_id"],
        schema=SCHEMA,
    )

    op.create_table(
        "source_aliases",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("table_or_operation", sa.String(length=128), nullable=False),
        sa.Column("alias", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            [f"{SCHEMA}.companies.company_id"],
            name="fk_source_aliases_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            [f"{SCHEMA}.data_sources.source_id"],
            name="fk_source_aliases_source_id_data_sources",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_source_aliases"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_app_meta_source_aliases_company_id", "source_aliases", ["company_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_app_meta_source_aliases_source_id", "source_aliases", ["source_id"], schema=SCHEMA
    )


def downgrade() -> None:
    op.drop_table("source_aliases", schema=SCHEMA)
    op.drop_table("tabular_datasets", schema=SCHEMA)
    op.drop_table("source_credentials", schema=SCHEMA)
    op.drop_table("data_sources", schema=SCHEMA)
