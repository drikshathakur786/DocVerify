"""Tests for Qdrant + BM25 hybrid retrieval, RRF, and retrieval evaluation."""

from __future__ import annotations

from docverify.core.chunking import chunk_document
from docverify.core.parsing import parse_text
from docverify.core.retrieval import HybridRetriever, reciprocal_rank_fusion
from docverify.eval.generator import generate_agreement
from docverify.eval.retrieval_eval import evaluate_retrieval


def test_hybrid_retriever_filters_by_doc_id_and_is_idempotent() -> None:
    doc_a = parse_text(
        "1. RENT: Monthly rent is Rs. 25,000/-.\n2. NOTICE: 30 days written notice.",
        doc_id="doc_a",
    )
    doc_b = parse_text(
        "1. RENT: Monthly rent is Rs. 99,000/-.\n2. LOCK-IN: 12 months lock-in.",
        doc_id="doc_b",
    )

    retriever = HybridRetriever()
    chunks_a = chunk_document(doc_a, min_chunk_chars=10)
    chunks_b = chunk_document(doc_b, min_chunk_chars=10)
    retriever.index_chunks("doc_a", chunks_a)
    # Re-indexing doc_a must stay idempotent without duplicate hits.
    retriever.index_chunks("doc_a", chunks_a)
    retriever.index_chunks("doc_b", chunks_b)

    hits_a = retriever.retrieve("doc_a", "monthly rent", top_k=3, mode="hybrid")
    assert hits_a
    assert all(h.chunk.doc_id == "doc_a" for h in hits_a)
    assert any("25,000" in h.chunk.text for h in hits_a)

    hits_excluded = retriever.retrieve(
        "doc_a",
        "notice",
        top_k=2,
        mode="bm25",
        exclude_chunk_ids={hits_a[0].chunk.chunk_id},
    )
    assert all(h.chunk.chunk_id != hits_a[0].chunk.chunk_id for h in hits_excluded)


def test_reciprocal_rank_fusion_merges_lists() -> None:
    doc = parse_text("1. RENT: 20000.\n2. DEPOSIT: 60000.\n3. NOTICE: 30 days.")
    chunks = chunk_document(doc, min_chunk_chars=5)
    fused = reciprocal_rank_fusion([chunks[:2], [chunks[1], chunks[2]]], top_k=3)
    # Chunk[1] appears in both lists, so it should rank highest.
    assert fused[0].chunk.chunk_id == chunks[1].chunk_id


def test_retrieval_eval_recall_at_k() -> None:
    from docverify.domains.rental.schema import RentalAgreementExtraction

    fields = list(RentalAgreementExtraction.model_fields.keys())
    records = [generate_agreement(f"ret_{i}", "dev", 200 + i, fields)[1] for i in range(5)]
    summary = evaluate_retrieval(records, split="dev", mode="hybrid")
    assert summary.num_queries > 0
    assert summary.recall_at_5 >= 0.85
