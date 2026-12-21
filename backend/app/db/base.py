"""SQLAlchemy 2.0 DeclarativeBase pinned to the isolated `app_meta` schema.

Keeping every Control Plane table in `app_meta` enforces Three-Store Isolation:
the analytical SQL Agent never receives database credentials with access to
`app_meta`, preventing prompt-injected SQL from ever reading auth or audit rows.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

APP_META_SCHEMA = "app_meta"

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp (replaces deprecated datetime.utcnow)."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(
        schema=APP_META_SCHEMA,
        naming_convention=NAMING_CONVENTION,
    )
