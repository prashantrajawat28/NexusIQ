"""ChromaDB Vector Store wrapper with strict tenant & privacy metadata filtering.

Every retrieval query enforces:
    company_id == current_company
    AND (is_private == False OR uploaded_by_user_id == current_user_id)
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import chromadb

from app.core.config import Settings, get_settings
from app.services.chunker import PreparedChunk

_COLLECTION_NAME = "nexusiq_documents"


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


class VectorStore:
    """Thin ChromaDB adapter supporting persistent disk storage and ephemeral test stores."""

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

    def query_chunks(
        self,
        *,
        query_embedding: list[float],
        company_id: str,
        user_id: int | None,
        top_k: int = 6,
        allowed_doc_ids: list[str] | None = None,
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

        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, total_items),
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        ids = (results.get("ids") or [[]])[0]
        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        dists = (results.get("distances") or [[]])[0]

        retrieved: list[RetrievedChunk] = []
        for chunk_id, doc_text, meta, dist in zip(ids, docs, metas, dists, strict=False):
            similarity = max(0.0, round(1.0 - float(dist), 4))
            img = str(meta.get("image_id") or "") or None
            retrieved.append(
                RetrievedChunk(
                    chunk_id=str(chunk_id),
                    doc_id=str(meta["doc_id"]),
                    filename=str(meta["filename"]),
                    page_number=int(meta["page_number"]),
                    section_heading=str(meta.get("section_heading") or ""),
                    context_header=str(meta.get("context_header") or ""),
                    text=str(doc_text),
                    image_id=img,
                    score=similarity,
                )
            )
        return retrieved


@lru_cache(maxsize=1)
def get_vector_store() -> VectorStore:
    """Singleton persistent ChromaDB store (overridden in tests)."""
    return VectorStore.persistent()
