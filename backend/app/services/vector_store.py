"""Hybrid Vector + BM25 RRF Store wrapper over ChromaDB with strict tenant isolation.

Every retrieval query enforces:
    company_id == current_company
    AND (is_private == False OR uploaded_by_user_id == current_user_id)

When `query_text` is provided, fuses Dense cosine-similarity rankings from ChromaDB
with sparse BM25 lexical rankings using Reciprocal Rank Fusion (RRF, k=60) so both
semantic meaning ("doctor note" -> "medical certificate") and exact codes/clauses
("Clause 4.2.1", "PO-2091") rank at the top.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import chromadb

from app.core.config import Settings, get_settings
from app.services.chunker import PreparedChunk

_COLLECTION_NAME = "nexusiq_documents"
_TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    doc_id: str
    filename: str
    page_number: int
    section_heading: str
    context_header: str
    text: str
    image_id: str | None
    score: float


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def compute_bm25_scores(
    query_text: str,
    documents: dict[str, str],
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> dict[str, float]:
    """Compute Okapi BM25 lexical relevance scores across `{chunk_id: text}`."""
    query_tokens = _tokenize(query_text)
    if not query_tokens or not documents:
        return {}

    tokenized_docs: dict[str, list[str]] = {cid: _tokenize(txt) for cid, txt in documents.items()}
    n_docs = len(tokenized_docs)
    avg_dl = sum(len(toks) for toks in tokenized_docs.values()) / max(n_docs, 1)

    df: Counter[str] = Counter()
    for toks in tokenized_docs.values():
        for tok in set(toks):
            df[tok] += 1

    scores: dict[str, float] = {}
    for cid, toks in tokenized_docs.items():
        if not toks:
            continue
        tf = Counter(toks)
        dl = len(toks)
        doc_score = 0.0
        for qtok in query_tokens:
            freq = tf.get(qtok, 0)
            if freq == 0:
                continue
            doc_freq = df.get(qtok, 0)
            idf = math.log(1.0 + (n_docs - doc_freq + 0.5) / (doc_freq + 0.5))
            denom = freq + k1 * (1.0 - b + b * (dl / max(avg_dl, 1.0)))
            doc_score += idf * ((freq * (k1 + 1.0)) / max(denom, 1e-9))
        if doc_score > 0.0:
            scores[cid] = doc_score
    return scores


def reciprocal_rank_fusion(
    dense_ids: list[str],
    bm25_ids: list[str],
    *,
    rrf_k: int = 60,
) -> list[tuple[str, float]]:
    """Combine Dense and BM25 ranked ID lists via Reciprocal Rank Fusion (RRF)."""
    fused: dict[str, float] = {}
    for rank, cid in enumerate(dense_ids, start=1):
        fused[cid] = fused.get(cid, 0.0) + 1.0 / (rrf_k + rank)
    for rank, cid in enumerate(bm25_ids, start=1):
        fused[cid] = fused.get(cid, 0.0) + 1.0 / (rrf_k + rank)
    return sorted(fused.items(), key=lambda item: item[1], reverse=True)


class VectorStore:
    """ChromaDB + BM25 RRF Hybrid Store supporting persistent and ephemeral test stores."""

    def __init__(self, client: Any, collection_name: str = _COLLECTION_NAME) -> None:
        self._client = client
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    @classmethod
    def persistent(cls, settings: Settings | None = None) -> VectorStore:
        cfg = settings or get_settings()
        chroma_path = Path(cfg.data_dir).resolve() / "chroma"
        chroma_path.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(chroma_path))
        return cls(client=client)

    @classmethod
    def ephemeral(cls, collection_name: str = _COLLECTION_NAME) -> VectorStore:
        client = chromadb.EphemeralClient()
        return cls(client=client, collection_name=collection_name)

    def upsert_chunks(
        self,
        *,
        chunks: list[PreparedChunk],
        embeddings: list[list[float]],
    ) -> int:
        if not chunks:
            return 0
        self._collection.upsert(
            ids=[c.chunk_id for c in chunks],
            embeddings=embeddings,
            documents=[c.enriched_text for c in chunks],
            metadatas=[
                {
                    "company_id": c.company_id,
                    "doc_id": c.doc_id,
                    "filename": c.filename,
                    "page_number": c.page_number,
                    "chunk_index": c.chunk_index,
                    "section_heading": c.section_heading,
                    "context_header": c.context_header,
                    "image_id": c.image_id or "",
                    "is_private": bool(c.is_private),
                    "uploaded_by_user_id": int(c.uploaded_by_user_id or -1),
                }
                for c in chunks
            ],
        )
        return len(chunks)

    def delete_by_doc_id(self, doc_id: str) -> None:
        self._collection.delete(where={"doc_id": doc_id})

    def count(self) -> int:
        return int(self._collection.count())

    def rehydrate_from_db(self, db: Any, embedder: Any) -> int:
        """Rebuild local ChromaDB vectors from persistent PostgreSQL `document_chunks`.

        Ensures uploaded PDFs and imported web pages survive ephemeral disk resets
        (such as Render Free Tier restarts/redeploys) without requiring manual re-upload.
        """
        if self._collection.count() > 0:
            return 0

        from sqlalchemy import select

        from app.db.tables import Document, DocumentChunk, DocumentPage

        rows = list(
            db.execute(
                select(DocumentChunk, Document)
                .join(Document, Document.doc_id == DocumentChunk.doc_id)
                .where(Document.status == "ready")
                .order_by(DocumentChunk.id.asc())
            ).all()
        )
        if not rows:
            return 0

        doc_ids = {doc_row.doc_id for _c, doc_row in rows}
        page_images: dict[tuple[str, int], str | None] = {}
        for page_row in db.scalars(
            select(DocumentPage).where(DocumentPage.doc_id.in_(doc_ids))
        ).all():
            page_images[(page_row.doc_id, page_row.page_number)] = page_row.image_id

        prepared: list[PreparedChunk] = []
        for chunk_row, doc_row in rows:
            prepared.append(
                PreparedChunk(
                    chunk_id=chunk_row.chunk_id,
                    doc_id=chunk_row.doc_id,
                    company_id=chunk_row.company_id,
                    filename=doc_row.filename,
                    page_number=chunk_row.page_number,
                    chunk_index=chunk_row.chunk_index,
                    section_heading=chunk_row.section_heading,
                    context_header=chunk_row.context_header,
                    raw_text=chunk_row.raw_text,
                    enriched_text=chunk_row.enriched_text,
                    image_id=page_images.get((chunk_row.doc_id, chunk_row.page_number)),
                    is_private=bool(doc_row.is_private),
                    uploaded_by_user_id=doc_row.uploaded_by_user_id,
                )
            )

        batch_size = 32
        total = 0
        for start in range(0, len(prepared), batch_size):
            batch = prepared[start : start + batch_size]
            vectors = embedder.embed_texts([c.enriched_text for c in batch])
            total += self.upsert_chunks(chunks=batch, embeddings=vectors)
        return total

    def query_chunks(
        self,
        *,
        query_embedding: list[float],
        company_id: str,
        user_id: int | None,
        top_k: int = 6,
        allowed_doc_ids: list[str] | None = None,
        query_text: str | None = None,
    ) -> list[RetrievedChunk]:
        if allowed_doc_ids is not None and len(allowed_doc_ids) == 0:
            return []

        privacy_clause: dict[str, Any] = (
            {
                "$or": [
                    {"is_private": False},
                    {"uploaded_by_user_id": int(user_id)},
                ]
            }
            if user_id is not None
            else {"is_private": False}
        )

        and_clauses: list[dict[str, Any]] = [
            {"company_id": company_id},
            privacy_clause,
        ]
        if allowed_doc_ids is not None:
            and_clauses.append({"doc_id": {"$in": allowed_doc_ids}})

        where_filter: dict[str, Any] = {"$and": and_clauses}

        total_items = self._collection.count()
        if total_items == 0:
            return []

        candidate_k = min(max(top_k * 4, 24), total_items) if query_text else min(top_k, total_items)
        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=candidate_k,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        ids = (results.get("ids") or [[]])[0]
        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        dists = (results.get("distances") or [[]])[0]

        dense_map: dict[str, RetrievedChunk] = {}
        dense_order: list[str] = []
        for chunk_id, doc_text, meta, dist in zip(ids, docs, metas, dists, strict=False):
            cid = str(chunk_id)
            similarity = max(0.0, round(1.0 - float(dist), 4))
            img = str(meta.get("image_id") or "") or None
            dense_map[cid] = RetrievedChunk(
                chunk_id=cid,
                doc_id=str(meta["doc_id"]),
                filename=str(meta["filename"]),
                page_number=int(meta["page_number"]),
                section_heading=str(meta.get("section_heading") or ""),
                context_header=str(meta.get("context_header") or ""),
                text=str(doc_text),
                image_id=img,
                score=similarity,
            )
            dense_order.append(cid)

        # Pure dense fallback when no query_text is supplied
        if not query_text or not query_text.strip():
            return [dense_map[cid] for cid in dense_order[:top_k]]

        # Pull tenant-scoped corpus (capped at 250 chunks) so exact BM25 matches aren't missed
        corpus_docs: dict[str, str] = {cid: ch.text for cid, ch in dense_map.items()}
        extra_meta: dict[str, dict[str, Any]] = {}
        try:
            scoped = self._collection.get(
                where=where_filter,
                limit=250,
                include=["documents", "metadatas"],
            )
            for s_id, s_doc, s_meta in zip(
                scoped.get("ids") or [],
                scoped.get("documents") or [],
                scoped.get("metadatas") or [],
                strict=False,
            ):
                cid = str(s_id)
                if cid not in corpus_docs and s_doc:
                    corpus_docs[cid] = str(s_doc)
                    extra_meta[cid] = dict(s_meta or {})
        except (ValueError, RuntimeError):
            pass

        bm25_scores = compute_bm25_scores(query_text, corpus_docs)
        bm25_order = [
            cid for cid, _sc in sorted(bm25_scores.items(), key=lambda x: x[1], reverse=True)
        ]

        if not bm25_order:
            return [dense_map[cid] for cid in dense_order[:top_k]]

        fused = reciprocal_rank_fusion(dense_order, bm25_order, rrf_k=60)
        max_rrf = fused[0][1] if fused else 1.0

        retrieved: list[RetrievedChunk] = []
        for cid, rrf_score in fused[:top_k]:
            if cid in dense_map:
                base = dense_map[cid]
                blended = round(max(base.score, min(1.0, rrf_score / max(max_rrf, 1e-9))), 4)
                retrieved.append(
                    RetrievedChunk(
                        chunk_id=base.chunk_id,
                        doc_id=base.doc_id,
                        filename=base.filename,
                        page_number=base.page_number,
                        section_heading=base.section_heading,
                        context_header=base.context_header,
                        text=base.text,
                        image_id=base.image_id,
                        score=blended,
                    )
                )
            elif cid in extra_meta:
                meta = extra_meta[cid]
                img = str(meta.get("image_id") or "") or None
                retrieved.append(
                    RetrievedChunk(
                        chunk_id=cid,
                        doc_id=str(meta["doc_id"]),
                        filename=str(meta["filename"]),
                        page_number=int(meta["page_number"]),
                        section_heading=str(meta.get("section_heading") or ""),
                        context_header=str(meta.get("context_header") or ""),
                        text=corpus_docs[cid],
                        image_id=img,
                        score=round(min(1.0, rrf_score / max(max_rrf, 1e-9)), 4),
                    )
                )
        return retrieved


@lru_cache(maxsize=1)
def get_vector_store() -> VectorStore:
    """Singleton persistent ChromaDB store (overridden in tests)."""
    return VectorStore.persistent()
