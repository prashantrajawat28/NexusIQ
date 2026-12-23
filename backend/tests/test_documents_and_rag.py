"""Integration tests for Sprint 2: Async 202 Upload, SKIP LOCKED Worker,
PyMuPDF Page Extraction, P0 Contextual Chunking, ChromaDB Search, Privacy & Tenancy.
"""

from __future__ import annotations

from datetime import timedelta

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.base import utc_now
from app.db.tables import IngestionJob, User
from app.services.ingestion_worker import process_ingestion_job
from app.services.jobs import claim_next_job, requeue_stale_jobs
from app.services.vector_store import VectorStore


def _bearer(client: TestClient, email: str, password: str = "StrongPass!123") -> dict[str, str]:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _make_sample_pdf_bytes() -> bytes:
    """Generate a real 2-page PDF in memory using PyMuPDF."""
    doc = pymupdf.open()
    page1 = doc.new_page()
    page1.insert_text(
        (72, 72),
        "Enterprise Refund Policy\n\n"
        "Customers on annual enterprise plans may request a full reimbursement "
        "within 30 calendar days of invoice date.",
    )
    page2 = doc.new_page()
    page2.insert_text(
        (72, 72),
        "Vendor Late Delivery Penalty\n\n"
        "Any supplier shipment delayed more than 5 business days incurs a "
        "late delivery penalty rate of 2.5 percent per delayed week.",
    )
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_pdf_upload_worker_contextual_chunking_audit_and_search(
    client: TestClient,
    seeded_users: dict[str, User],
    db_session: Session,
    vector_store: VectorStore,
    test_settings: Settings,
) -> None:
    _ = seeded_users
    admin_h = _bearer(client, "admin@acme.test")
    member_h = _bearer(client, "member@acme.test")
    viewer_h = _bearer(client, "viewer@acme.test")
    globex_viewer_h = _bearer(client, "viewer@globex.test")

    # Viewer cannot upload or inspect document library (RBAC check)
    pdf_bytes = _make_sample_pdf_bytes()
    r_viewer_up = client.post(
        "/documents/upload",
        headers=viewer_h,
        files={"file": ("vendor_contract.pdf", pdf_bytes, "application/pdf")},
    )
    assert r_viewer_up.status_code == 403
    assert client.get("/documents", headers=viewer_h).status_code == 403

    # Admin publishes company-wide public PDF -> 202 Accepted non-blocking
    r_up = client.post(
        "/documents/upload",
        headers=admin_h,
        files={"file": ("vendor_contract.pdf", pdf_bytes, "application/pdf")},
        data={"is_private": "false"},
    )
    assert r_up.status_code == 202
    up_data = r_up.json()
    doc_id = up_data["doc_id"]
    job_id = up_data["job_id"]
    assert up_data["status"] == "queued"

    # Worker claims job atomically and runs full pipeline
    claimed = claim_next_job(db_session, worker_id="test-worker-1")
    assert claimed is not None
    assert claimed.job_id == job_id
    assert claimed.status == "running"

    done_job = process_ingestion_job(
        db_session,
        claimed,
        vector_store=vector_store,
        settings=test_settings,
    )
    assert done_job.status == "completed"
    assert done_job.progress_pct == 100

    # P1 Admin Chunk Audit endpoint verifies P0 contextual headers & page thumbnails
    chunks_resp = client.get(f"/documents/{doc_id}/chunks", headers=member_h)
    assert chunks_resp.status_code == 200
    chunks = chunks_resp.json()
    assert len(chunks) == 2
    assert "[Document: vendor_contract.pdf | Section: Enterprise Refund Policy | Page 1]" in (
        chunks[0]["context_header"]
    )
    assert "[Document: vendor_contract.pdf | Section: Vendor Late Delivery Penalty | Page 2]" in (
        chunks[1]["context_header"]
    )
    assert chunks[1]["image_id"] == f"{doc_id}_p2"

    # Rendered PNG page thumbnail served cleanly to tenant & hidden from other tenants
    img_resp = client.get(f"/documents/page-image/{chunks[1]['image_id']}", headers=member_h)
    assert img_resp.status_code == 200
    assert img_resp.headers["content-type"] == "image/png"
    assert img_resp.content.startswith(b"\x89PNG")

    globex_admin_h = _bearer(client, "admin@globex.test")
    assert (
        client.get(
            f"/documents/page-image/{chunks[1]['image_id']}", headers=globex_admin_h
        ).status_code
        == 404
    )

    # Viewer in SAME company searches by meaning -> top hit is Page 2!
    search_resp = client.post(
        "/documents/search",
        headers=viewer_h,
        json={"query": "late delivery penalty rate supplier shipment", "top_k": 3},
    )
    assert search_resp.status_code == 200
    hits = search_resp.json()["hits"]
    assert len(hits) >= 1
    assert hits[0]["doc_id"] == doc_id
    assert hits[0]["page_number"] == 2
    assert "2.5 percent" in hits[0]["text"]
    assert hits[0]["image_id"] == f"{doc_id}_p2"

    # Viewer in DIFFERENT company (Globex) gets ZERO hits (strict tenant isolation)
    cross_search = client.post(
        "/documents/search",
        headers=globex_viewer_h,
        json={"query": "late delivery penalty rate", "top_k": 3},
    )
    assert cross_search.status_code == 200
    assert cross_search.json()["total_hits"] == 0


def test_private_document_scoping_disable_and_atomic_delete(
    client: TestClient,
    seeded_users: dict[str, User],
    db_session: Session,
    vector_store: VectorStore,
    test_settings: Settings,
) -> None:
    _ = seeded_users
    member_h = _bearer(client, "member@acme.test")
    viewer_h = _bearer(client, "viewer@acme.test")
    admin_h = _bearer(client, "admin@acme.test")

    secret_note = b"# Executive Bonus Formula\n\nConfidential Q4 bonus multiplier is 1.75x."
    r_up = client.post(
        "/documents/upload",
        headers=member_h,
        files={"file": ("private_bonus.md", secret_note, "text/markdown")},
        data={"is_private": "true"},
    )
    assert r_up.status_code == 202
    doc_id = r_up.json()["doc_id"]

    job = claim_next_job(db_session, worker_id="test-worker-2")
    assert job is not None
    process_ingestion_job(db_session, job, vector_store=vector_store, settings=test_settings)

    # Uploader (member) CAN search their private doc
    member_hits = client.post(
        "/documents/search",
        headers=member_h,
        json={"query": "Q4 bonus multiplier"},
    ).json()["hits"]
    assert len(member_hits) == 1
    assert member_hits[0]["doc_id"] == doc_id

    # Other users in the SAME company (viewer, admin) CANNOT see or search the private doc
    assert (
        client.post(
            "/documents/search",
            headers=viewer_h,
            json={"query": "Q4 bonus multiplier"},
        ).json()["total_hits"]
        == 0
    )
    assert (
        client.post(
            "/documents/search",
            headers=admin_h,
            json={"query": "Q4 bonus multiplier"},
        ).json()["total_hits"]
        == 0
    )

    # Disabling the doc immediately excludes it from search
    patch_resp = client.patch(
        f"/documents/{doc_id}/status",
        headers=member_h,
        json={"status": "disabled"},
    )
    assert patch_resp.status_code == 200
    assert (
        client.post(
            "/documents/search",
            headers=member_h,
            json={"query": "Q4 bonus multiplier"},
        ).json()["total_hits"]
        == 0
    )

    # Deleting the doc removes DB row, Chroma vectors, and disk file
    del_resp = client.delete(f"/documents/{doc_id}", headers=member_h)
    assert del_resp.status_code == 204
    assert client.get(f"/documents/{doc_id}/chunks", headers=member_h).status_code == 404


def test_stale_worker_heartbeat_recovery(
    client: TestClient,
    seeded_users: dict[str, User],
    db_session: Session,
) -> None:
    _ = seeded_users
    member_h = _bearer(client, "member@acme.test")
    r_up = client.post(
        "/documents/upload",
        headers=member_h,
        files={"file": ("handbook.txt", b"Onboarding handbook content.", "text/plain")},
        data={"is_private": "true"},
    )
    job_id = r_up.json()["job_id"]

    # Simulate a crashed worker whose heartbeat is 10 minutes old
    job = claim_next_job(db_session, worker_id="dead-worker")
    assert job is not None
    job.heartbeat_at = utc_now() - timedelta(minutes=10)
    db_session.commit()

    recovered = requeue_stale_jobs(db_session, stale_after_seconds=120)
    assert recovered == 1

    refreshed = db_session.scalar(select(IngestionJob).where(IngestionJob.job_id == job_id))
    assert refreshed is not None
    assert refreshed.status == "queued"
    assert refreshed.locked_by is None
