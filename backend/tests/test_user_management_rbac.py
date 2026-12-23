"""User management RBAC, session revocation & mandatory first-login password rotation tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.db.tables import User


def _login(client: TestClient, email: str, password: str = "StrongPass!123"):
    resp = client.post("/auth/login", json={"email": email, "password": password})
    return resp


def _bearer(client: TestClient, email: str, password: str = "StrongPass!123") -> dict[str, str]:
    resp = _login(client, email, password)
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_admin_cannot_create_or_edit_users_in_another_company(
    client: TestClient,
    seeded_users: dict[str, User],
) -> None:
    acme_admin_h = _bearer(client, "admin@acme.test")
    globex_admin = seeded_users["globex_admin"]

    # Cross-tenant create -> 403
    r_create = client.post(
        "/users",
        headers=acme_admin_h,
        json={
            "email": "intruder@globex.test",
            "full_name": "Intruder",
            "password": "TempPassword!123",
            "role": "member",
            "company_id": "globex",
        },
    )
    assert r_create.status_code == 403

    # Cross-tenant edit & deactivate -> 404 (prevents cross-tenant ID probing)
    assert (
        client.patch(
            f"/users/{globex_admin.id}",
            headers=acme_admin_h,
            json={"full_name": "Hijacked Name"},
        ).status_code
        == 404
    )
    assert client.delete(f"/users/{globex_admin.id}", headers=acme_admin_h).status_code == 404


def test_admin_cannot_create_or_promote_or_modify_super_admin(
    client: TestClient,
    seeded_users: dict[str, User],
) -> None:
    acme_admin_h = _bearer(client, "admin@acme.test")
    acme_member = seeded_users["acme_member"]
    super_admin = seeded_users["super_admin"]

    # Cannot create a super_admin
    r_create = client.post(
        "/users",
        headers=acme_admin_h,
        json={
            "email": "newsuper@acme.test",
            "full_name": "Fake Super",
            "password": "TempPassword!123",
            "role": "super_admin",
        },
    )
    assert r_create.status_code == 403

    # Cannot promote existing member to super_admin
    r_promote = client.patch(
        f"/users/{acme_member.id}",
        headers=acme_admin_h,
        json={"role": "super_admin"},
    )
    assert r_promote.status_code == 403

    # Cannot edit or deactivate an existing super_admin
    assert (
        client.patch(
            f"/users/{super_admin.id}",
            headers=acme_admin_h,
            json={"role": "viewer"},
        ).status_code
        == 403
    )
    assert client.delete(f"/users/{super_admin.id}", headers=acme_admin_h).status_code == 403


def test_member_and_viewer_cannot_manage_users_at_all(
    client: TestClient,
    seeded_users: dict[str, User],
) -> None:
    target = seeded_users["acme_viewer"]
    for email in ("member@acme.test", "viewer@acme.test"):
        hdr = _bearer(client, email)
        assert client.get("/users", headers=hdr).status_code == 403
        assert (
            client.post(
                "/users",
                headers=hdr,
                json={
                    "email": f"blocked_{email}",
                    "full_name": "Blocked",
                    "password": "TempPassword!123",
                    "role": "viewer",
                },
            ).status_code
            == 403
        )
        assert (
            client.patch(f"/users/{target.id}", headers=hdr, json={"full_name": "No"}).status_code
            == 403
        )
        assert client.delete(f"/users/{target.id}", headers=hdr).status_code == 403


def test_deactivated_user_loses_access_and_refresh_token_immediately(
    client: TestClient,
    seeded_users: dict[str, User],
) -> None:
    member = seeded_users["acme_member"]
    admin_h = _bearer(client, "admin@acme.test")

    # Member logs in and captures BOTH access JWT and refresh cookie
    login_resp = _login(client, "member@acme.test")
    assert login_resp.status_code == 200
    member_jwt = login_resp.json()["access_token"]
    refresh_cookie = login_resp.cookies.get("nexusiq_refresh_token")
    assert refresh_cookie

    # Admin deactivates member
    del_resp = client.delete(f"/users/{member.id}", headers=admin_h)
    assert del_resp.status_code == 200
    assert del_resp.json()["is_active"] is False

    # Existing access JWT is immediately rejected on /auth/me and /chat
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {member_jwt}"}).status_code == 401
    assert (
        client.post(
            "/chat",
            headers={"Authorization": f"Bearer {member_jwt}"},
            json={"message": "hello"},
        ).status_code
        == 401
    )

    # Refresh cookie is also revoked -> 401
    client.cookies.set("nexusiq_refresh_token", refresh_cookie, path="/auth")
    refresh_resp = client.post("/auth/refresh")
    assert refresh_resp.status_code == 401


def test_new_user_must_change_temporary_password_on_first_login(
    client: TestClient,
    seeded_users: dict[str, User],
) -> None:
    _ = seeded_users
    admin_h = _bearer(client, "admin@acme.test")

    # Admin creates a new team member with a temporary password
    create_resp = client.post(
        "/users",
        headers=admin_h,
        json={
            "email": "newbie@acme.test",
            "full_name": "New Analyst",
            "password": "TempPassword!123",
            "role": "member",
        },
    )
    assert create_resp.status_code == 201
    assert create_resp.json()["must_change_password"] is True

    # New user logs in with temporary password
    login_resp = _login(client, "newbie@acme.test", "TempPassword!123")
    assert login_resp.status_code == 200
    assert login_resp.json()["user"]["must_change_password"] is True
    temp_h = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

    # Blocked from workspace endpoints (/chat, /documents) until password is rotated
    assert client.post("/chat", headers=temp_h, json={"message": "hello"}).status_code == 403
    assert client.get("/documents", headers=temp_h).status_code == 403

    # Cannot reuse the exact same temporary password
    same_pw = client.post(
        "/auth/change-password",
        headers=temp_h,
        json={"current_password": "TempPassword!123", "new_password": "TempPassword!123"},
    )
    assert same_pw.status_code == 400

    # Rotating to a new password clears must_change_password and unlocks the workspace
    rotated = client.post(
        "/auth/change-password",
        headers=temp_h,
        json={"current_password": "TempPassword!123", "new_password": "BrandNewPassword!456"},
    )
    assert rotated.status_code == 200
    assert rotated.json()["user"]["must_change_password"] is False
    new_h = {"Authorization": f"Bearer {rotated.json()['access_token']}"}

    assert client.post("/chat", headers=new_h, json={"message": "hello"}).status_code == 200
    assert client.get("/documents", headers=new_h).status_code == 200
