"""SQLAlchemy engine and session lifecycle for the Control Plane (`app_meta`)."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.base import APP_META_SCHEMA


def build_engine(database_url: str | None = None, echo: bool | None = None) -> Engine:
    """Create a SQLAlchemy Engine with PostgreSQL pooling or SQLite schema translation."""
    settings = get_settings()
    url = database_url or settings.database_url
    sql_echo = settings.db_echo if echo is None else echo

    if url.startswith("sqlite"):
        return create_engine(
            url,
            echo=sql_echo,
            connect_args={"check_same_thread": False},
            execution_options={"schema_translate_map": {APP_META_SCHEMA: None}},
        )

    return create_engine(
        url,
        echo=sql_echo,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Lazy singleton Engine so importing modules never opens a socket prematurely."""
    return build_engine()


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Return a cached sessionmaker bound to the Control Plane engine."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped DB session per HTTP request."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_db_connection(db: Session) -> bool:
    """Execute a minimal `SELECT 1` liveness probe against PostgreSQL."""
    result = db.execute(text("SELECT 1")).scalar()
    return result == 1
