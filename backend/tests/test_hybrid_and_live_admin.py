"""Tests for Group A: BM25+RRF Hybrid Search, Live API Keys CRUD, and Live Accuracy Checks."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.db.tables import User
from app.services.vector_store import compute_bm25_scores, reciprocal_rank_fusion


def _bearer(client: TestClient, email: str, password: str = "StrongPass!123") -> dict[str, str]:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_bm25_and_rrf_boost_exact_clause_code_matches() -> None:
    docs = {
        "c1": "General employee handbook overview and office hours.",
        "c2": "Clause 4.2.1 specifies a 2.5% penalty on overdue purchase order PO-2091.",
        "c3": "Annual leave policy and public holidays calendar.",
    }
    bm25 = compute_bm25_scores("Clause 4.2.1 PO-2091", docs)
    assert "c2" in bm25
    ranked_bm25 = [cid for cid, _ in sorted(bm25.items(), key=lambda x: x[1], reverse=True)]
    assert ranked_bm25[0] == "c2"

    # Even if dense search ranked c1 first, RRF with BM25 promotes c2 to the top
    fused = reciprocal_rank_fusion(["c1", "c2", "c3"], ["c2", "c3", "c1"])
    assert fused[0][0] == "c2"


def test_api_keys_crud_and_rbac(client: TestClient, seeded_users: dict[str, User]) -> None:
    _ = seeded_users
    admin_hdr = _bearer(client, "admin@acme.test")
    viewer_hdr = _bearer(client, "viewer@acme.test")

    # Viewer cannot manage API keys
    assert client.get("/api-keys", headers=viewer_hdr).status_code == 403

    # Admin creates a live API key -> raw_key returned once, SHA-256 hash persisted
    create_resp = client.post(
        "/api-keys",
        headers=admin_hdr,
        json={"label": "Storefront Shadow Widget", "rate_limit_per_minute": 90},
    )
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()
    assert created["raw_key"].startswith("nx_live_")
    assert created["key_hash"].startswith("sha256:")
    assert created["status"] == "active"

    # List returns hashed key only (no raw_key field)
    list_resp = client.get("/api-keys", headers=admin_hdr)
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert any(k["id"] == created["id"] and "raw_key" not in k for k in items)

    # Revoke marks key inactive
    del_resp = client.delete(f"/api-keys/{created['id']}", headers=admin_hdr)
    assert del_resp.status_code == 204
    after = client.get("/api-keys", headers=admin_hdr).json()
    revoked = next(k for k in after if k["id"] == created["id"])
    assert revoked["status"] == "revoked"
    assert revoked["is_active"] is False


def test_evaluations_summary_reports_live_chat_metrics(
    client: TestClient, seeded_users: dict[str, User]
) -> None:
    _ = seeded_users
    hdr = _bearer(client, "admin@acme.test")

    # Run one conversational turn so chat_messages has live data
    chat_resp = client.post("/chat", headers=hdr, json={"message": "hello"})
    assert chat_resp.status_code == 200

    eval_resp = client.get("/evaluations/summary", headers=hdr)
    assert eval_resp.status_code == 200, eval_resp.text
    data = eval_resp.json()
    assert data["total_turns"] >= 1
    assert data["verified_turns"] >= 1
    assert data["verified_rate_pct"] > 0
    assert len(data["recent_turns"]) >= 1
    assert data["recent_turns"][0]["question"] == "hello"
