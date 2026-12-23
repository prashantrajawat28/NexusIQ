"""Add must_change_password flag to users for mandatory first-login temporary password rotation.

Revision ID: 0007_user_must_change_password
Revises: 0006_chunk_embeddings
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_user_must_change_password"
down_revision: str | Sequence[str] | None = "0006_chunk_embeddings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app_meta"


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("users", "must_change_password", schema=SCHEMA)
