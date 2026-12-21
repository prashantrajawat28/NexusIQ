"""Sprint 4 Chat Messages, Temporally Versioned User Memories & HITL Approvals.

Revision ID: 0004_sprint4_chat_and_memory
Revises: 0003_sprint3_data_sources
Create Date: 2026-12-21
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_sprint4_chat_and_memory"
down_revision: str | Sequence[str] | None = "0003_sprint3_data_sources"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app_meta"
JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "chat_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("route", sa.String(length=32), nullable=True),
        sa.Column("both_mode", sa.String(length=32), nullable=True),
        sa.Column("sql", sa.Text(), nullable=True),
        sa.Column("citations", JSON_TYPE, nullable=False),
        sa.Column("chart_spec", JSON_TYPE, nullable=True),
        sa.Column("abstained", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            [f"{SCHEMA}.companies.company_id"],
            name="fk_chat_messages_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.users.id"],
            name="fk_chat_messages_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_messages"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_app_meta_chat_messages_company_id", "chat_messages", ["company_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_app_meta_chat_messages_session_id", "chat_messages", ["session_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_app_meta_chat_messages_user_id", "chat_messages", ["user_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_app_meta_chat_messages_created_at", "chat_messages", ["created_at"], schema=SCHEMA
    )
    op.create_index(
        "ix_chat_messages_company_session_created",
        "chat_messages",
        ["company_id", "session_id", "created_at"],
        schema=SCHEMA,
    )

    op.create_table(
        "user_memories",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("fact_type", sa.String(length=64), nullable=False),
        sa.Column("fact_text", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superseded_by", sa.Integer(), nullable=True),
        sa.Column("source_session_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            [f"{SCHEMA}.companies.company_id"],
            name="fk_user_memories_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.users.id"],
            name="fk_user_memories_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["superseded_by"],
            [f"{SCHEMA}.user_memories.id"],
            name="fk_user_memories_superseded_by_user_memories",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_memories"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_app_meta_user_memories_company_id", "user_memories", ["company_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_app_meta_user_memories_user_id", "user_memories", ["user_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_app_meta_user_memories_valid_to", "user_memories", ["valid_to"], schema=SCHEMA
    )
    op.create_index(
        "ix_user_memories_scope_active",
        "user_memories",
        ["company_id", "user_id", "valid_to"],
        schema=SCHEMA,
    )
    op.create_index(
        "ix_user_memories_scope_fact_type",
        "user_memories",
        ["company_id", "user_id", "fact_type"],
        schema=SCHEMA,
    )

    op.create_table(
        "hitl_approvals",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("action_id", sa.String(length=64), nullable=False),
        sa.Column("thread_id", sa.String(length=64), nullable=False),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("payload", JSON_TYPE, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            [f"{SCHEMA}.companies.company_id"],
            name="fk_hitl_approvals_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.users.id"],
            name="fk_hitl_approvals_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_hitl_approvals"),
        sa.UniqueConstraint("action_id", name="uq_hitl_approvals_action_id"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_app_meta_hitl_approvals_company_id", "hitl_approvals", ["company_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_app_meta_hitl_approvals_user_id", "hitl_approvals", ["user_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_app_meta_hitl_approvals_thread_id", "hitl_approvals", ["thread_id"], schema=SCHEMA
    )
    op.create_index(
        "ix_hitl_approvals_company_status",
        "hitl_approvals",
        ["company_id", "status"],
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_table("hitl_approvals", schema=SCHEMA)
    op.drop_table("user_memories", schema=SCHEMA)
    op.drop_table("chat_messages", schema=SCHEMA)
