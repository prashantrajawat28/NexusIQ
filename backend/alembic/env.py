"""Alembic migration environment pinned strictly to the `app_meta` schema."""

from __future__ import annotations

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool, text

from alembic import context
from app.core.config import get_settings
from app.db import tables  # noqa: F401  # Register all ORM models on Base.metadata
from app.db.base import APP_META_SCHEMA, Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _include_object(
    object_: object,
    name: str | None,
    type_: str,
    reflected: bool,
    compare_to: object,
) -> bool:
    """Restrict Alembic inspection solely to the Control Plane `app_meta` schema."""
    if type_ == "table":
        schema = getattr(object_, "schema", None)
        return schema == APP_META_SCHEMA
    return True


def _database_url() -> str:
    return get_settings().database_url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emits raw SQL without an active DB connection)."""
    url = _database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_object=_include_object,
        version_table_schema=APP_META_SCHEMA,
    )

    with context.begin_transaction():
        context.execute(f"CREATE SCHEMA IF NOT EXISTS {APP_META_SCHEMA}")
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode, ensuring `app_meta` exists before migrating."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _database_url()

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        is_postgres = connection.dialect.name == "postgresql"
        if is_postgres:
            connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {APP_META_SCHEMA}"))
            connection.commit()

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=is_postgres,
            include_object=_include_object if is_postgres else None,
            version_table_schema=APP_META_SCHEMA if is_postgres else None,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
