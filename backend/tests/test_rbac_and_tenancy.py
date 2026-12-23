"""Integration tests for 4-role RBAC matrix, multi-tenant isolation,
admin lockout guardrails, company onboarding, audit trail, and idempotent seeding.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.seed import seed_initial_admin
from app.db.tables import User


def _bearer(client: TestClient, email: str, password: str = "StrongPass!123") -> dict[str, str]:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_four_role_rbac_enforcement_matrix(
    client: TestClient, seeded_users: dict[str, User]
) -> None:
    _ = seeded_users
    viewer_h = _bearer(client, "viewer@acme.test")
    member_h = _bearer(client, "member@acme.test")
    admin_h = _bearer(client, "admin@acme.test")
    super_h = _bearer(client, "super@acme.test")

    # Viewer & Member blocked from /users, /audit, /companies
    for headers in (viewer_h, member_h):
        assert client.get("/users", headers=headers).status_code == 403
        assert client.get("/audit", headers=headers).status_code == 403
        assert client.get("/companies", headers=headers).status_code == 403

    # Tenant Admin allowed on /users & /audit, blocked from /companies
    assert client.get("/users", headers=admin_h).status_code == 200
    assert client.get("/audit", headers=admin_h).status_code == 200
    assert client.get("/companies", headers=admin_h).status_code == 403

    # Super Admin allowed everywhere
    assert client.get("/companies", headers=super_h).status_code == 200
    assert client.get("/users", headers=super_h).status_code == 200
    assert client.get("/audit", headers=super_h).status_code == 200


def test_multi_tenant_isolation_and_existence_oracle_protection(
    client: TestClient, seeded_users: dict[str, User]
) -> None:
    acme_admin_h = _bearer(client, "admin@acme.test")
    globex_viewer = seeded_users["globex_viewer"]

    # Acme admin sees ONLY acme users
    users_resp = client.get("/users", headers=acme_admin_h)
    assert users_resp.status_code == 200
    emails = {u["email"] for u in users_resp.json()}
    assert "viewer@acme.test" in emails
    assert "viewer@globex.test" not in emails

    # Cross-tenant PATCH/DELETE returns 404 (not 403 existence leak)
    patch_cross = client.patch(
        f"/users/{globex_viewer.id}",
        headers=acme_admin_h,
        json={"role": "member"},
    )
    assert patch_cross.status_code == 404

    delete_cross = client.delete(f"/users/{globex_viewer.id}", headers=acme_admin_h)
    assert delete_cross.status_code == 404

    # Acme admin cannot create users in Globex or mint a super_admin
    create_cross = client.post(
        "/users",
        headers=acme_admin_h,
        json={
            "email": "intruder@globex.test",
            "password": "StrongPass!123",
            "role": "viewer",
            "company_id": "globex",
        },
    )
    assert create_cross.status_code == 403

    create_super = client.post(
        "/users",
        headers=acme_admin_h,
        json={
            "email": "fake-super@acme.test",
            "password": "StrongPass!123",
            "role": "super_admin",
        },
    )
    assert create_super.status_code == 403


def test_self_deactivation_and_last_active_admin_guards(
    client: TestClient, seeded_users: dict[str, User]
) -> None:
    globex_admin = seeded_users["globex_admin"]
    globex_admin_h = _bearer(client, "admin@globex.test")

    # 1. Self-deactivation blocked
    r_self_del = client.delete(f"/users/{globex_admin.id}", headers=globex_admin_h)
    assert r_self_del.status_code == 400
    assert "cannot deactivate yourself" in r_self_del.json()["detail"].lower()

    r_self_patch = client.patch(
        f"/users/{globex_admin.id}",
        headers=globex_admin_h,
        json={"is_active": False},
    )
    assert r_self_patch.status_code == 400

    # 2. Last active admin cannot demote themselves to member
    r_last_demote = client.patch(
        f"/users/{globex_admin.id}",
        headers=globex_admin_h,
        json={"role": "member"},
    )
    assert r_last_demote.status_code == 400
    assert "last active admin" in r_last_demote.json()["detail"].lower()

    # 3. Create a second active admin in Globex -> now demoting the first succeeds!
    create_second = client.post(
        "/users",
        headers=globex_admin_h,
        json={
            "email": "admin2@globex.test",
            "full_name": "Globex Admin 2",
            "password": "StrongPass!123",
            "role": "admin",
        },
    )
    assert create_second.status_code == 201
    second_id = create_second.json()["id"]

    # Second admin rotates their temporary password on first login, then deactivates the first admin
    admin2_temp_h = _bearer(client, "admin2@globex.test")
    rot = client.post(
        "/auth/change-password",
        headers=admin2_temp_h,
        json={"current_password": "StrongPass!123", "new_password": "Admin2NewPass!456"},
    )
    assert rot.status_code == 200
    admin2_h = {"Authorization": f"Bearer {rot.json()['access_token']}"}
    deact_first = client.delete(f"/users/{globex_admin.id}", headers=admin2_h)
    assert deact_first.status_code == 200
    assert deact_first.json()["is_active"] is False

    # And second admin is now the last active admin -> cannot demote themselves
    r_second_demote = client.patch(
        f"/users/{second_id}",
        headers=admin2_h,
        json={"role": "viewer"},
    )
    assert r_second_demote.status_code == 400


def test_super_admin_company_lifecycle_and_suspension_blocks_tenant(
    client: TestClient, seeded_users: dict[str, User]
) -> None:
    _ = seeded_users
    super_h = _bearer(client, "super@acme.test")
    globex_viewer_h = _bearer(client, "viewer@globex.test")

    # Onboard new tenant
    created = client.post(
        "/companies",
        headers=super_h,
        json={"company_id": "initech", "name": "Initech LLC"},
    )
    assert created.status_code == 201
    assert created.json()["company_id"] == "initech"

    # Duplicate slug rejected with 409
    dup = client.post(
        "/companies",
        headers=super_h,
        json={"company_id": "initech", "name": "Duplicate"},
    )
    assert dup.status_code == 409

    # Super admin cannot suspend own active tenant
    own_suspend = client.patch(
        "/companies/acme",
        headers=super_h,
        json={"status": "suspended"},
    )
    assert own_suspend.status_code == 400

    # Suspending globex immediately blocks globex users' existing JWTs
    assert client.get("/auth/me", headers=globex_viewer_h).status_code == 200
    susp = client.patch(
        "/companies/globex",
        headers=super_h,
        json={"status": "suspended"},
    )
    assert susp.status_code == 200
    assert client.get("/auth/me", headers=globex_viewer_h).status_code == 403


def test_audit_trail_records_events_and_is_tenant_scoped(
    client: TestClient, seeded_users: dict[str, User]
) -> None:
    _ = seeded_users
    acme_admin_h = _bearer(client, "admin@acme.test")
    globex_admin_h = _bearer(client, "admin@globex.test")

    client.post(
        "/users",
        headers=acme_admin_h,
        json={
            "email": "analyst@acme.test",
            "full_name": "Acme Analyst",
            "password": "StrongPass!123",
            "role": "member",
        },
    )

    acme_audit = client.get("/audit", headers=acme_admin_h).json()
    actions = [row["action"] for row in acme_audit["items"]]
    assert "auth.login" in actions
    assert "user.create" in actions
    assert all(row["company_id"] == "acme" for row in acme_audit["items"])

    # Globex admin must never see Acme audit entries
    globex_audit = client.get("/audit", headers=globex_admin_h).json()
    assert all(row["company_id"] == "globex" for row in globex_audit["items"])
    assert "user.create" not in [row["action"] for row in globex_audit["items"]]


def test_seed_initial_admin_is_idempotent(
    db_session: Session, test_settings: Settings
) -> None:
    company1, user1, created1 = seed_initial_admin(db_session, settings=test_settings)
    assert created1 is True
    assert company1.company_id == test_settings.bootstrap_company_id
    assert user1.role == "super_admin"

    company2, user2, created2 = seed_initial_admin(db_session, settings=test_settings)
    assert created2 is False
    assert company2.id == company1.id
    assert user2.id == user1.id
