"""Hybrid retrieval combining Qdrant dense vector search, BM25 keyword search, and RRF."""

from __future__ import annotations

import hashlib
import math
import re
import uuid
from abc import ABC, abstractmethod
from typing import Literal

from pydantic import BaseModel

from docverify.core.chunking import Chunk
from docverify.core.logging import get_logger

logger = get_logger(__name__)

RetrievalMode = Literal["dense", "bm25", "hybrid"]
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer used for BM25 indexing and hashing embeddings."""
    return _TOKEN_RE.findall(text.lower())


class RetrievalHit(BaseModel):
    """A single retrieved chunk with its ranking score and retrieval source."""

    chunk: Chunk
    score: float
    source: RetrievalMode


class Embedder(ABC):
    """Abstract text embedding interface."""

    dim: int

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of document passages."""

    @abstractmethod
    def embed_query(self, query: str) -> list[float]:
        """Embed a single retrieval query."""


class SentenceTransformerEmbedder(Embedder):
    """Local sentence-transformers embedder defaulting to BAAI/bge-small-en-v1.5."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        self.model_name = model_name
        self.dim = 384
        self._model = None

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            logger.info(
                "Loading sentence-transformers model",
                extra={"event": "embedder_load", "model": self.model_name},
            )
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        vecs = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [v.tolist() for v in vecs]

    def embed_query(self, query: str) -> list[float]:
        model = self._load()
        prefixed = f"{_BGE_QUERY_PREFIX}{query}" if "bge" in self.model_name.lower() else query
        vec = model.encode([prefixed], normalize_embeddings=True, show_progress_bar=False)[0]
        return vec.tolist()


class HashingEmbedder(Embedder):
    """Zero-network deterministic feature-hashing embedder for fast tests and offline CI."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = tokenize(text)
        # Include character trigrams for resilience against minor typos.
        features = list(tokens)
        joined = " ".join(tokens)
        for i in range(max(0, len(joined) - 2)):
            features.append(joined[i : i + 3])
        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        return vec

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self._embed_one(query)


def reciprocal_rank_fusion(
    ranked_lists: list[list[Chunk]],
    *,
    rrf_k: int = 60,
    top_k: int = 5,
) -> list[RetrievalHit]:
    """Fuse multiple ranked chunk lists using Reciprocal Rank Fusion (RRF)."""
    scores: dict[str, float] = {}
    by_id: dict[str, Chunk] = {}

    for chunks in ranked_lists:
        for rank, chunk in enumerate(chunks, start=1):
            by_id[chunk.chunk_id] = chunk
            scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (rrf_k + rank)

    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:top_k]
    return [
        RetrievalHit(chunk=by_id[cid], score=round(score, 6), source="hybrid")
        for cid, score in ordered
    ]


class HybridRetriever:
    """Indexes document chunks into Qdrant + BM25 and serves dense/bm25/hybrid queries."""

    def __init__(
        self,
        *,
        embedder: Embedder | None = None,
        qdrant_url: str | None = None,
        qdrant_api_key: str | None = None,
        collection_name: str = "docverify_chunks",
    ) -> None:
        from qdrant_client import QdrantClient

        self.embedder = embedder or HashingEmbedder()
        self.collection_name = collection_name
        if qdrant_url:
            self._qdrant = QdrantClient(url=qdrant_url, api_key=qdrant_api_key)
        else:
            self._qdrant = QdrantClient(location=":memory:")
        self._chunks_by_doc: dict[str, list[Chunk]] = {}
        self._bm25_by_doc: dict[str, tuple[object, list[Chunk]]] = {}
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        from qdrant_client.models import Distance, VectorParams

        collections = [c.name for c in self._qdrant.get_collections().collections]
        if self.collection_name not in collections:
            self._qdrant.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=self.embedder.dim, distance=Distance.COSINE),
            )

    def index_chunks(self, doc_id: str, chunks: list[Chunk]) -> int:
        """Idempotently index all chunks for `doc_id` into Qdrant and BM25."""
        from qdrant_client.models import FieldCondition, Filter, MatchValue, PointStruct

        # Remove existing points for this doc_id so re-ingestion stays idempotent.
        self._qdrant.delete(
            collection_name=self.collection_name,
            points_selector=Filter(
                must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))]
            ),
        )

        if not chunks:
            self._chunks_by_doc[doc_id] = []
            return 0

        vectors = self.embedder.embed_documents([c.text for c in chunks])
        points = [
            PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_DNS, chunk.chunk_id)),
                vector=vec,
                payload=chunk.model_dump(),
            )
            for chunk, vec in zip(chunks, vectors, strict=True)
        ]
        self._qdrant.upsert(collection_name=self.collection_name, points=points)

        from rank_bm25 import BM25Okapi

        tokenized = [tokenize(c.text) or ["_empty_"] for c in chunks]
        bm25 = BM25Okapi(tokenized)
        self._chunks_by_doc[doc_id] = list(chunks)
        self._bm25_by_doc[doc_id] = (bm25, list(chunks))
        return len(chunks)

    def retrieve(
        self,
        doc_id: str,
        query: str,
        *,
        top_k: int = 5,
        mode: RetrievalMode = "hybrid",
        exclude_chunk_ids: set[str] | None = None,
    ) -> list[RetrievalHit]:
        """Retrieve top-k chunks for `doc_id` using dense, BM25, or hybrid RRF."""
        excluded = exclude_chunk_ids or set()
        fetch_k = top_k + len(excluded) + 3

        if mode == "dense":
            hits = self._search_dense(doc_id, query, fetch_k)
            return [h for h in hits if h.chunk.chunk_id not in excluded][:top_k]

        if mode == "bm25":
            hits = self._search_bm25(doc_id, query, fetch_k)
            return [h for h in hits if h.chunk.chunk_id not in excluded][:top_k]

        dense_chunks = [
            h.chunk
            for h in self._search_dense(doc_id, query, fetch_k)
            if h.chunk.chunk_id not in excluded
        ]
        bm25_chunks = [
            h.chunk
            for h in self._search_bm25(doc_id, query, fetch_k)
            if h.chunk.chunk_id not in excluded
        ]
        return reciprocal_rank_fusion([dense_chunks, bm25_chunks], top_k=top_k)

    def _search_dense(self, doc_id: str, query: str, limit: int) -> list[RetrievalHit]:
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        qvec = self.embedder.embed_query(query)
        resp = self._qdrant.query_points(
            collection_name=self.collection_name,
            query=qvec,
            query_filter=Filter(
                must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))]
            ),
            limit=max(1, limit),
        )
        return [
            RetrievalHit(
                chunk=Chunk.model_validate(pt.payload),
                score=round(float(pt.score), 6),
                source="dense",
            )
            for pt in resp.points
            if pt.payload is not None
        ]

    def _search_bm25(self, doc_id: str, query: str, limit: int) -> list[RetrievalHit]:
        entry = self._bm25_by_doc.get(doc_id)
        if not entry:
            return []
        bm25, chunks = entry
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        scores = bm25.get_scores(q_tokens)  # type: ignore[attr-defined]
        ranked = sorted(
            zip(chunks, scores, strict=True),
            key=lambda item: (-float(item[1]), item[0].chunk_id),
        )[:limit]
        return [
            RetrievalHit(chunk=chunk, score=round(float(score), 6), source="bm25")
            for chunk, score in ranked
        ]
