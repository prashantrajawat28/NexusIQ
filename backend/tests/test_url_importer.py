"""Security & functional tests for SSRF-hardened web page URL import and DB vector rehydration."""

from __future__ import annotations

import gzip
import socket
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.tables import Document, DocumentChunk
from app.services.embeddings import get_embedder
from app.services.ingestion_worker import process_ingestion_job
from app.services.jobs import claim_next_job
from app.services.url_importer import (
    ImportedWebPage,
    URLImportError,
    fetch_and_extract_url,
    validate_url_and_resolve,
)
from app.services.vector_store import VectorStore


def _fake_resolver_for(ip: str):
    def _resolve(host: str, port: int, type: int = 0):
        family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        sockaddr = (ip, port, 0, 0) if family == socket.AF_INET6 else (ip, port)
        return [(family, socket.SOCK_STREAM, 6, "", sockaddr)]

    return _resolve


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://0.0.0.0/",
        "http://127.0.0.1/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "http://192.168.1.1/admin",
        "http://224.0.0.1/multicast",
        "https://example.com:8443/docs",
        "http://example.com:8080/docs",
        "https://user:pass@example.com/secret",
        "file:///etc/passwd",
        "ftp://example.com/file.txt",
    ],
)
def test_blocks_non_global_ips_bad_ports_and_credentials(bad_url: str) -> None:
    with pytest.raises(URLImportError):
        validate_url_and_resolve(bad_url)


def test_blocks_hostname_resolving_to_ipv4_mapped_loopback() -> None:
    with pytest.raises(URLImportError, match="non-public"):
        validate_url_and_resolve(
            "https://mapped-loopback.example.com/docs",
            resolver=_fake_resolver_for("::ffff:127.0.0.1"),
        )


def test_dns_rebinding_uses_pinned_validated_ip_and_resolves_once() -> None:
    """Even if a second DNS lookup would return 127.0.0.1, only the first validated IP is used."""
    calls: list[str] = []

    def rebinding_resolver(host: str, port: int, type: int = 0):
        calls.append(host)
        ip = "93.184.216.34" if len(calls) == 1 else "127.0.0.1"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    captured_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        html = (
            "<html><head><title>Support FAQ</title></head><body>"
            "<h1>Support FAQ</h1>"
            "<p>Our support team responds to all customer inquiries within 24 business hours "
            "and provides full refund coverage within 14 days of purchase.</p>"
            "</body></html>"
        )
        return httpx.Response(200, headers={"Content-Type": "text/html; charset=utf-8"}, content=html.encode())

    page = fetch_and_extract_url(
        "https://rebind.example.com/faq",
        resolver=rebinding_resolver,
        transport=httpx.MockTransport(handler),
    )

    assert len(calls) == 1, "Resolver must only be called once per hop to prevent DNS rebinding"
    assert len(captured_requests) == 1
    req = captured_requests[0]
    assert req.url.host == "93.184.216.34"
    assert req.headers["host"] == "rebind.example.com"
    assert req.extensions.get("sni_hostname") == "rebind.example.com"
    assert page.title == "Support FAQ"
    assert "24 business hours" in page.markdown_content


def test_blocks_redirect_to_localhost() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/secret"})

    with pytest.raises(URLImportError, match="non-public"):
        fetch_and_extract_url(
            "https://public.example.com/start",
            resolver=_fake_resolver_for("93.184.216.34"),
            transport=httpx.MockTransport(handler),
        )


def test_blocks_oversized_compressed_gzip_response_while_streaming() -> None:
    """A tiny gzip payload that expands past the 2 MB decompressed cap must be aborted mid-stream."""
    big_plain = ("<p>" + ("A" * 1000) + "</p>") * 2400  # ~2.4 MB uncompressed
    compressed = gzip.compress(big_plain.encode("utf-8"))
    assert len(compressed) < 50_000  # tiny compressed wire payload

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "text/html", "Content-Encoding": "gzip"},
            content=compressed,
        )

    with pytest.raises(URLImportError, match="size limit"):
        fetch_and_extract_url(
            "https://bomb.example.com/gzip",
            max_bytes=2 * 1024 * 1024,
            resolver=_fake_resolver_for("93.184.216.34"),
            transport=httpx.MockTransport(handler),
        )


def test_rejects_empty_js_rendered_spa_page() -> None:
    spa_html = (
        "<!doctype html><html><head><title>React App</title></head>"
        "<body><noscript>Enable JS</noscript><div id='root'></div>"
        "<script src='/static/js/bundle.js'></script></body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "text/html"}, content=spa_html.encode())

    with pytest.raises(URLImportError, match="No readable text found"):
        fetch_and_extract_url(
            "https://spa.example.com/",
            resolver=_fake_resolver_for("93.184.216.34"),
            transport=httpx.MockTransport(handler),
        )


def _login_admin(client: TestClient) -> str:
    resp = client.post(
        "/auth/login",
        json={"email": "admin@acme.test", "password": "StrongPass!123"},
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_import_url_reimport_replaces_chunks_and_rehydrates_from_db(
    client: TestClient,
    seeded_users: dict[str, object],
    db_session: Session,
    vector_store: VectorStore,
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ = seeded_users
    token = _login_admin(client)
    headers = {"Authorization": f"Bearer {token}"}

    first_page = ImportedWebPage(
        source_url="https://docs.example.com/leave-policy",
        title="Leave Policy V1",
        markdown_content="# Leave Policy V1\n\nEmployees receive 10 casual leaves per year under version one.",
        text_length=72,
    )
    monkeypatch.setattr("app.api.routes.documents.fetch_and_extract_url", lambda _url: first_page)

    r1 = client.post("/documents/import-url", json={"url": first_page.source_url}, headers=headers)
    assert r1.status_code == 202
    body1 = r1.json()
    assert body1["replaced_existing"] is False
    assert body1["source_url"] == first_page.source_url

    job1 = claim_next_job(db_session, worker_id="test-worker")
    assert job1 is not None
    process_ingestion_job(db_session, job1, vector_store=vector_store, settings=test_settings)

    # Re-import the SAME URL with updated text -> same doc_id, old chunks replaced
    second_page = ImportedWebPage(
        source_url="https://docs.example.com/leave-policy",
        title="Leave Policy V2",
        markdown_content="# Leave Policy V2\n\nEmployees now receive 15 casual leaves per year under version two.",
        text_length=76,
    )
    monkeypatch.setattr("app.api.routes.documents.fetch_and_extract_url", lambda _url: second_page)

    r2 = client.post("/documents/import-url", json={"url": second_page.source_url}, headers=headers)
    assert r2.status_code == 202
    body2 = r2.json()
    assert body2["replaced_existing"] is True
    assert body2["doc_id"] == body1["doc_id"]

    job2 = claim_next_job(db_session, worker_id="test-worker")
    assert job2 is not None
    process_ingestion_job(db_session, job2, vector_store=vector_store, settings=test_settings)

    docs = list(db_session.scalars(select(Document).where(Document.source_url == second_page.source_url)).all())
    assert len(docs) == 1
    chunks = list(db_session.scalars(select(DocumentChunk).where(DocumentChunk.doc_id == docs[0].doc_id)).all())
    assert len(chunks) >= 1
    assert any("15 casual leaves" in c.raw_text for c in chunks)
    assert all("10 casual leaves" not in c.raw_text for c in chunks)

    # Simulate ephemeral disk restart: brand-new empty VectorStore rehydrates from DB!
    fresh_store = VectorStore.ephemeral(collection_name=f"rehydrate_{uuid.uuid4().hex[:10]}")
    assert fresh_store.count() == 0
    restored = fresh_store.rehydrate_from_db(db=db_session, embedder=get_embedder(test_settings))
    assert restored == len(chunks)
    assert fresh_store.count() == len(chunks)
