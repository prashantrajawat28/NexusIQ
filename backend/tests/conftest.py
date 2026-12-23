"""Pytest fixtures for isolated Sprint 1 Control Plane tests."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.rate_limit import reset_rate_limits
from app.core.security import hash_password
from app.db.base import APP_META_SCHEMA, Base
from app.db.session import get_db
from app.db.tables import Company, User
from app.main import create_app
from app.services.vector_store import VectorStore


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        database_url="sqlite:///:memory:",
        data_dir=str(tmp_path / "data"),
        jwt_secret_key="test-jwt-secret-key-with-more-than-thirty-two-bytes",
        cookie_secure=False,
        cors_origins=["http://localhost:5173"],
        runtime_profile="cloud_hybrid",
        llm_provider="openai",
        embedding_provider="local_hash",
        ocr_provider="none",
        openai_api_key="sk-test-secret-should-never-leak",
    )


@pytest.fixture()
def vector_store() -> VectorStore:
    return VectorStore.ephemeral(collection_name=f"test_docs_{uuid.uuid4().hex[:12]}")


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        execution_options={"schema_translate_map": {APP_META_SCHEMA: None}},
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn: Any, _record: Any) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(
    db_session: Session,
    test_settings: Settings,
    vector_store: VectorStore,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.core.security.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.routes.health.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.routes.auth.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.routes.documents.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.routes.sources.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.routes.chat.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.routes.external_chat.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.graph.multi_agent_graph.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.llm.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.storage.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.tabular_loader.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.embeddings.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.services.ingestion_worker.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.routes.documents.get_vector_store", lambda: vector_store)
    monkeypatch.setattr("app.api.routes.chat.get_vector_store", lambda: vector_store)
    monkeypatch.setattr("app.api.routes.external_chat.get_vector_store", lambda: vector_store)
    monkeypatch.setattr("app.graph.multi_agent_graph.get_vector_store", lambda: vector_store)
    monkeypatch.setattr("app.services.ingestion_worker.get_vector_store", lambda: vector_store)

    app = create_app(settings=test_settings)

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db

    with TestClient(app) as test_client:
        reset_rate_limits()
        yield test_client

    reset_rate_limits()
    app.dependency_overrides.clear()
    get_settings.cache_clear()


@pytest.fixture()
def seeded_users(db_session: Session) -> dict[str, User]:
    """Create two tenants (`acme` & `globex`) with users across all 4 RBAC roles."""
    acme = Company(company_id="acme", name="Acme Corp", status="active", config={})
    globex = Company(company_id="globex", name="Globex Inc", status="active", config={})
    db_session.add_all([acme, globex])
    db_session.flush()

    pw_hash = hash_password("StrongPass!123")
    users = {
        "super_admin": User(
            company_id="acme",
            email="super@acme.test",
            full_name="Super Admin",
            password_hash=pw_hash,
            role="super_admin",
            is_active=True,
        ),
        "acme_admin": User(
            company_id="acme",
            email="admin@acme.test",
            full_name="Acme Admin",
            password_hash=pw_hash,
            role="admin",
            is_active=True,
        ),
        "acme_member": User(
            company_id="acme",
            email="member@acme.test",
            full_name="Acme Member",
            password_hash=pw_hash,
            role="member",
            is_active=True,
        ),
        "acme_viewer": User(
            company_id="acme",
            email="viewer@acme.test",
            full_name="Acme Viewer",
            password_hash=pw_hash,
            role="viewer",
            is_active=True,
        ),
        "globex_admin": User(
            company_id="globex",
            email="admin@globex.test",
            full_name="Globex Admin",
            password_hash=pw_hash,
            role="admin",
            is_active=True,
        ),
        "globex_viewer": User(
            company_id="globex",
            email="viewer@globex.test",
            full_name="Globex Viewer",
            password_hash=pw_hash,
            role="viewer",
            is_active=True,
        ),
    }
    db_session.add_all(users.values())
    db_session.commit()
    for user in users.values():
        db_session.refresh(user)
    return users
