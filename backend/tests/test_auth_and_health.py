"""Integration tests for /health, security headers, Argon2id login,
rotating refresh token replay detection, logout, /auth/me, and password rotation.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.tables import User


def _login(client: TestClient, email: str, password: str = "StrongPass!123") -> dict:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_health_endpoint_and_zero_trust_security_headers(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["runtime"]["runtime_profile"] == "cloud_hybrid"
    assert body["runtime"]["llm_provider"] == "openai"
    assert body["runtime"]["llm_configured"] is True
    assert "sk-test-secret" not in resp.text

    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert len(resp.headers["x-request-id"]) >= 16


def test_health_returns_503_when_database_unreachable(
    client: TestClient, monkeypatch: object
) -> None:
    import pytest

    assert isinstance(monkeypatch, pytest.MonkeyPatch)
    monkeypatch.setattr("app.api.routes.health.check_db_connection", lambda _db: False)
    resp = client.get("/health")
    assert resp.status_code == 503
    assert resp.json()["status"] == "degraded"
    assert resp.json()["database"] == "unreachable"


def test_login_sets_httponly_cookie_and_no_store_header(
    client: TestClient, seeded_users: dict[str, User], test_settings: Settings
) -> None:
    _ = seeded_users
    resp = client.post(
        "/auth/login",
        json={"email": "viewer@acme.test", "password": "StrongPass!123"},
    )
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "no-store"
    assert test_settings.refresh_cookie_name in resp.cookies

    set_cookie = resp.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie
    assert "path=/auth" in set_cookie

    data = resp.json()
    assert data["user"]["email"] == "viewer@acme.test"
    assert data["user"]["permissions"] == ["chat"]
    assert "password_hash" not in data["user"]


def test_invalid_login_hides_account_existence(
    client: TestClient, seeded_users: dict[str, User]
) -> None:
    _ = seeded_users
    r_missing = client.post(
        "/auth/login",
        json={"email": "nobody@acme.test", "password": "StrongPass!123"},
    )
    r_wrong_pw = client.post(
        "/auth/login",
        json={"email": "viewer@acme.test", "password": "WrongPassword!"},
    )
    assert r_missing.status_code == 401
    assert r_wrong_pw.status_code == 401
    assert r_missing.json()["detail"] == r_wrong_pw.json()["detail"]


def test_refresh_token_rotation_and_replay_revokes_entire_family(
    client: TestClient, seeded_users: dict[str, User], test_settings: Settings
) -> None:
    _ = seeded_users
    cookie_name = test_settings.refresh_cookie_name

    # Step 1: Login issues refresh token T1
    r1 = client.post(
        "/auth/login",
        json={"email": "member@acme.test", "password": "StrongPass!123"},
    )
    assert r1.status_code == 200
    t1 = r1.cookies.get(cookie_name)
    assert t1 is not None

    # Step 2: Legitimate refresh rotates T1 -> T2
    r2 = client.post("/auth/refresh", cookies={cookie_name: t1})
    assert r2.status_code == 200
    t2 = r2.cookies.get(cookie_name)
    assert t2 is not None
    assert t2 != t1

    # Step 3: Attacker replays stolen T1 -> 401 + Set-Cookie clear + entire family revoked!
    r_replay = client.post("/auth/refresh", cookies={cookie_name: t1})
    assert r_replay.status_code == 401
    assert "reuse detected" in r_replay.json()["detail"].lower()
    assert "max-age=0" in r_replay.headers.get("set-cookie", "").lower()

    # Step 4: Victim's T2 (same family) is now revoked too -> breach contained!
    r_t2_after_breach = client.post("/auth/refresh", cookies={cookie_name: t2})
    assert r_t2_after_breach.status_code == 401


def test_logout_revokes_refresh_cookie(
    client: TestClient, seeded_users: dict[str, User], test_settings: Settings
) -> None:
    _ = seeded_users
    cookie_name = test_settings.refresh_cookie_name

    login_resp = client.post(
        "/auth/login",
        json={"email": "viewer@acme.test", "password": "StrongPass!123"},
    )
    access_token = login_resp.json()["access_token"]
    refresh_token = login_resp.cookies.get(cookie_name)
    assert refresh_token is not None

    logout_resp = client.post(
        "/auth/logout",
        headers={"Authorization": f"Bearer {access_token}"},
        cookies={cookie_name: refresh_token},
    )
    assert logout_resp.status_code == 204

    # Reusing the logged-out refresh token must fail
    refresh_after = client.post("/auth/refresh", cookies={cookie_name: refresh_token})
    assert refresh_after.status_code == 401


def test_auth_me_blocks_mass_assignment_and_change_password_revokes_other_devices(
    client: TestClient, seeded_users: dict[str, User], test_settings: Settings
) -> None:
    _ = seeded_users
    cookie_name = test_settings.refresh_cookie_name

    # Device 1 logs in
    d1 = client.post(
        "/auth/login",
        json={"email": "viewer@acme.test", "password": "StrongPass!123"},
    )
    d1_refresh = d1.cookies.get(cookie_name)
    assert d1_refresh is not None

    # Device 2 logs in
    d2 = client.post(
        "/auth/login",
        json={"email": "viewer@acme.test", "password": "StrongPass!123"},
    )
    d2_access = d2.json()["access_token"]

    # Attempt mass-assignment privilege escalation on PATCH /auth/me
    patch_resp = client.patch(
        "/auth/me",
        headers={"Authorization": f"Bearer {d2_access}"},
        json={"full_name": "Updated Viewer", "role": "super_admin", "is_active": False},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["full_name"] == "Updated Viewer"
    assert patch_resp.json()["role"] == "viewer"
    assert patch_resp.json()["is_active"] is True

    # Change password on Device 2 -> Device 1's refresh token must be revoked immediately!
    cp_resp = client.post(
        "/auth/change-password",
        headers={"Authorization": f"Bearer {d2_access}"},
        json={
            "current_password": "StrongPass!123",
            "new_password": "EvenStrongerPassword!456",
        },
    )
    assert cp_resp.status_code == 200
    d2_new_refresh = cp_resp.cookies.get(cookie_name)
    assert d2_new_refresh is not None

    # Device 1's old refresh cookie fails
    assert client.post("/auth/refresh", cookies={cookie_name: d1_refresh}).status_code == 401
    # Device 2's fresh refresh cookie succeeds
    assert client.post("/auth/refresh", cookies={cookie_name: d2_new_refresh}).status_code == 200


def test_deactivated_user_jwt_is_rejected_immediately(
    client: TestClient, seeded_users: dict[str, User], db_session: Session
) -> None:
    token_data = _login(client, "viewer@acme.test")
    headers = {"Authorization": f"Bearer {token_data['access_token']}"}
    assert client.get("/auth/me", headers=headers).status_code == 200

    # Deactivate in DB while JWT is still unexpired
    viewer = seeded_users["acme_viewer"]
    viewer.is_active = False
    db_session.commit()

    resp = client.get("/auth/me", headers=headers)
    assert resp.status_code == 401
    assert "deactivated" in resp.json()["detail"].lower()
