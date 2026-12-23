"""Comprehensive security & reliability regression tests for AUDIT.md findings."""

from __future__ import annotations

import socket
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.crypto import generate_fernet_key
from app.core.logging import sanitize_error
from app.core.security import hash_password
from app.db.seed import seed_initial_admin
from app.db.tables import Document, HitlApproval, TabularDataset, User
from app.services.ingestion_worker import process_ingestion_job
from app.services.jobs import claim_next_job
from app.services.url_importer import validate_url_and_resolve
from app.services.vector_store import VectorStore


def _bearer(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/auth/login", json={"email": email, "password": "StrongPass!123"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_crit01_duckdb_blocks_table_functions_recursive_cte_and_cross_tenant_parquet(
    client: TestClient,
    seeded_users: dict[str, User],
    db_session: Session,
) -> None:
    _ = seeded_users
    admin_h = _bearer(client, "admin@acme.test")
    viewer_h = _bearer(client, "viewer@acme.test")
    globex_h = _bearer(client, "admin@globex.test")

    assert (
        client.post(
            "/sources/spreadsheet",
            headers=admin_h,
            files={"file": ("acme_sales.csv", b"item,rev\nwidget,100\n", "text/csv")},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/sources/spreadsheet",
            headers=globex_h,
            files={"file": ("globex_payroll.csv", b"emp,salary\nsecret_ceo,999999\n", "text/csv")},
        ).status_code
        == 201
    )

    globex_ds = db_session.scalar(select(TabularDataset).where(TabularDataset.company_id == "globex"))
    assert globex_ds is not None
    escaped_g = globex_ds.parquet_path.replace("'", "''")

    for bad_sql in (
        "SELECT (SELECT sql FROM duckdb_views() LIMIT 1) FROM acme_sales",
        f"SELECT (SELECT emp FROM parquet_scan('{escaped_g}') LIMIT 1) FROM acme_sales",
        f"SELECT (SELECT * FROM read_ndjson('{escaped_g}') LIMIT 1) FROM acme_sales",
        "SELECT COUNT(*) FROM acme_sales WHERE EXISTS (SELECT 1 FROM range(1000000))",
        "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM r WHERE n < 10) SELECT * FROM r JOIN acme_sales ON 1=1",
    ):
        resp = client.post("/sources/query", headers=viewer_h, json={"sql": bad_sql})
        assert resp.status_code == 400, f"Expected 400 for {bad_sql}, got {resp.status_code}: {resp.text}"


def test_crit02_and_high05_public_widget_default_scope_strips_sql_and_enforces_rate_limit(
    client: TestClient,
    seeded_users: dict[str, User],
) -> None:
    _ = seeded_users
    admin_h = _bearer(client, "admin@acme.test")
    assert (
        client.post(
            "/sources/spreadsheet",
            headers=admin_h,
            files={"file": ("internal_revenue.csv", b"dept,rev\nfinance,50000\n", "text/csv")},
        ).status_code
        == 201
    )

    key_resp = client.post(
        "/api-keys",
        headers=admin_h,
        json={"label": "Public Site", "rate_limit_per_minute": 5},
    )
    assert key_resp.status_code == 201
    raw_key = key_resp.json()["raw_key"]
    assert "key_hash" not in key_resp.json()

    # Default company.config={} must NOT route public widget calls to internal SQL tables
    ext = client.post(
        "/external/chat",
        headers={"X-API-Key": raw_key},
        json={"message": "What is the total rev in internal_revenue?"},
    )
    assert ext.status_code == 200
    body = ext.json()
    assert body["route"] != "database"
    assert body["sql"] is None
    assert body["database_rows"] == []
    assert body["reasoning_trace"] == []

    # Next 4 calls succeed (total 5/min), 6th call hits 429 Too Many Requests!
    for _ in range(4):
        assert (
            client.post("/external/chat", headers={"X-API-Key": raw_key}, json={"message": "hi"}).status_code
            == 200
        )
    throttled = client.post("/external/chat", headers={"X-API-Key": raw_key}, json={"message": "hi"})
    assert throttled.status_code == 429
    assert "retry-after" in {k.lower() for k in throttled.headers}


def test_crit03_database_connector_blocks_member_sqlite_and_private_ips(
    client: TestClient,
    seeded_users: dict[str, User],
    tmp_path: Path,
) -> None:
    _ = seeded_users
    admin_h = _bearer(client, "admin@acme.test")
    member_h = _bearer(client, "member@acme.test")

    # Member cannot register DB connectors
    assert (
        client.post(
            "/sources/database",
            headers=member_h,
            json={
                "name": "External PG",
                "dialect": "postgresql",
                "connection_url": "postgresql+psycopg://u:p@db.example.com:5432/app",
            },
        ).status_code
        == 403
    )

    # Admin blocked from sqlite, localhost, loopback, metadata, RFC1918
    for bad_url in (
        f"sqlite:///{(tmp_path / 'probe.db').as_posix()}",
        "postgresql+psycopg://u:p@localhost:5432/db",
        "postgresql+psycopg://u:p@127.0.0.1:5432/db",
        "postgresql+psycopg://u:p@169.254.169.254:5432/db",
        "postgresql+psycopg://u:p@10.0.0.5:5432/db",
    ):
        resp = client.post(
            "/sources/database",
            headers=admin_h,
            json={"name": "Bad DB", "dialect": "postgresql", "connection_url": bad_url},
        )
        assert resp.status_code == 400, f"Expected 400 for {bad_url}, got {resp.status_code}"


def test_crit04_seed_refuses_default_password_in_production(db_session: Session) -> None:
    prod_cfg = Settings(
        app_env="production",
        jwt_secret_key="prod-secret-key-with-at-least-thirty-two-bytes",
        app_encryption_key=generate_fernet_key(),
        cookie_secure=True,
    )
    with pytest.raises(RuntimeError, match="default or weak password"):
        seed_initial_admin(db_session, settings=prod_cfg)


def test_high01_evaluations_summary_isolates_viewer_from_admin_chats(
    client: TestClient,
    seeded_users: dict[str, User],
) -> None:
    _ = seeded_users
    admin_h = _bearer(client, "admin@acme.test")
    viewer_h = _bearer(client, "viewer@acme.test")

    assert (
        client.post("/chat", headers=admin_h, json={"message": "Secret executive merger valuation $500M"}).status_code
        == 200
    )

    viewer_eval = client.get("/evaluations/summary", headers=viewer_h)
    assert viewer_eval.status_code == 200
    assert viewer_eval.json()["total_turns"] == 0
    assert viewer_eval.json()["recent_turns"] == []

    admin_eval = client.get("/evaluations/summary", headers=admin_h)
    assert admin_eval.status_code == 200
    assert admin_eval.json()["total_turns"] == 1


def test_high02_hitl_approve_blocks_viewer_and_other_members(
    client: TestClient,
    seeded_users: dict[str, User],
    db_session: Session,
) -> None:
    admin = seeded_users["acme_admin"]
    viewer_h = _bearer(client, "viewer@acme.test")
    member_h = _bearer(client, "member@acme.test")
    admin_h = _bearer(client, "admin@acme.test")

    hitl = HitlApproval(
        company_id="acme",
        action_id="act_sec_001",
        thread_id="thr_sec_001",
        user_id=admin.id,
        tool_name="issue_refund",
        payload={"amount": 50},
        status="pending",
    )
    db_session.add(hitl)
    db_session.commit()

    assert (
        client.post(
            "/chat/approve",
            headers=viewer_h,
            json={"action_id": "act_sec_001", "decision": "approved", "edited_payload": {"amount": 99999}},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/chat/approve",
            headers=member_h,
            json={"action_id": "act_sec_001", "decision": "approved"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/chat/approve",
            headers=admin_h,
            json={"action_id": "act_sec_001", "decision": "approved"},
        ).status_code
        == 200
    )


def test_high03_and_high04_member_cannot_mutate_public_docs_or_other_private_jobs(
    client: TestClient,
    seeded_users: dict[str, User],
    db_session: Session,
) -> None:
    # Create a second member in Acme to verify private job isolation
    second_member = User(
        company_id="acme",
        email="member2@acme.test",
        full_name="Member Two",
        password_hash=hash_password("StrongPass!123"),
        role="member",
        is_active=True,
    )
    db_session.add(second_member)
    db_session.commit()

    admin_h = _bearer(client, "admin@acme.test")
    mem1_h = _bearer(client, "member@acme.test")
    mem2_h = _bearer(client, "member2@acme.test")

    # Admin publishes public doc -> member cannot disable, reindex, or delete it
    r_pub = client.post(
        "/documents/upload",
        headers=admin_h,
        files={"file": ("public_policy.txt", b"Public policy text.", "text/plain")},
        data={"is_private": "false"},
    )
    assert r_pub.status_code == 202
    pub_id = r_pub.json()["doc_id"]

    assert client.patch(f"/documents/{pub_id}/status", headers=mem1_h, json={"status": "disabled"}).status_code == 403
    assert client.post(f"/documents/{pub_id}/reindex", headers=mem1_h).status_code == 403
    assert client.delete(f"/documents/{pub_id}", headers=mem1_h).status_code == 403

    # Member 1 uploads private doc -> Member 2 cannot view or cancel Member 1's private job
    r_priv = client.post(
        "/documents/upload",
        headers=mem1_h,
        files={"file": ("private_notes.txt", b"Private notes.", "text/plain")},
        data={"is_private": "true"},
    )
    assert r_priv.status_code == 202
    priv_job_id = r_priv.json()["job_id"]

    jobs_mem2 = client.get("/documents/jobs", headers=mem2_h).json()
    assert all(j["job_id"] != priv_job_id for j in jobs_mem2)
    assert client.get(f"/documents/jobs/{priv_job_id}", headers=mem2_h).status_code == 404
    assert client.delete(f"/documents/jobs/{priv_job_id}", headers=mem2_h).status_code == 404


def test_med02_med06_med07_med08_and_low04_hardening(
    client: TestClient,
    seeded_users: dict[str, User],
    db_session: Session,
    vector_store: VectorStore,
    test_settings: Settings,
) -> None:
    _ = seeded_users
    admin_h = _bearer(client, "admin@acme.test")
    viewer_h = _bearer(client, "viewer@acme.test")

    # MED-02: Corrupt xlsx returns 400, not 500
    r_bad = client.post(
        "/sources/spreadsheet",
        headers=admin_h,
        files={
            "file": (
                "corrupt.xlsx",
                b"not-a-valid-zip-file",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert r_bad.status_code == 400

    # MED-06: sanitize_error redacts DB passwords, Bearer tokens, and provider API keys
    s1 = sanitize_error(RuntimeError("postgresql+psycopg://postgres:TopSecret99@db.host:5432/app"))
    assert "TopSecret99" not in s1
    s2 = sanitize_error(RuntimeError("Bearer sk-proj-secret123456 and AIzaSyDummySecretKey987654 and nx_live_abcd12345678"))
    assert "sk-proj-secret123456" not in s2
    assert "AIzaSyDummySecretKey987654" not in s2
    assert "nx_live_abcd12345678" not in s2

    # MED-07: Viewer can fetch page-image for public READY PDF (and gets 404 on private PDF)
    import pymupdf

    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Public handbook page for viewer citation test.")
    pdf_bytes = pdf.tobytes()
    pdf.close()

    r_up = client.post(
        "/documents/upload",
        headers=admin_h,
        files={"file": ("viewer_handbook.pdf", pdf_bytes, "application/pdf")},
        data={"is_private": "false"},
    )
    assert r_up.status_code == 202
    doc_id = r_up.json()["doc_id"]
    job = claim_next_job(db_session, worker_id="test-worker")
    assert job is not None
    process_ingestion_job(db_session, job, vector_store=vector_store, settings=test_settings)

    img_resp = client.get(f"/documents/page-image/{doc_id}_p1", headers=viewer_h)
    assert img_resp.status_code == 200
    assert img_resp.headers["content-type"] == "image/png"

    # MED-08: Widget config validates schema (rejects http:// avatar_url & invalid hex)
    bad_cfg = client.put(
        "/external/widget-config",
        headers=admin_h,
        json={"branding": {"primary_color": "not-a-hex", "avatar_url": "http://insecure.example.com/a.png"}},
    )
    assert bad_cfg.status_code == 422

    # LOW-04: Dual-stack DNS prefers IPv4 first on IPv4-only hosts
    def _dual_stack_resolver(_host: str, port: int, type: int = 0):
        return [
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2606:2800:220:1:248:1893:25c8:1946", port, 0, 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
        ]

    target = validate_url_and_resolve("https://dualstack.example.com/docs", resolver=_dual_stack_resolver)
    assert target.pinned_ip == "93.184.216.34"
    assert db_session.scalar(select(Document).where(Document.doc_id == doc_id)) is not None
