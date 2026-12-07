"""Retrieval evaluation measuring Recall@k across dense, BM25, and hybrid modes."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from docverify.core.chunking import Chunk, chunk_document
from docverify.core.retrieval import Embedder, HashingEmbedder, HybridRetriever, RetrievalMode
from docverify.core.schemas import DocumentRecord
from docverify.domains.rental.schema import RENTAL_FIELD_DESCRIPTIONS
from docverify.eval.generator import load_split_records


class RetrievalEvalSummary(BaseModel):
    """Aggregate Recall@k summary for one retrieval mode."""

    mode: RetrievalMode
    split: str
    num_queries: int
    recall_at_1: float
    recall_at_3: float
    recall_at_5: float
    mrr: float


def _spans_overlap(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def _hit_matches_gt(chunk: Chunk, gt_entry: dict[str, Any]) -> bool:
    span = gt_entry.get("char_span")
    if span and len(span) == 2 and _spans_overlap((chunk.char_start, chunk.char_end), (span[0], span[1])):
        return True
    quote = gt_entry.get("evidence_quote")
    return bool(quote and quote[:30] in chunk.text)


def evaluate_retrieval(
    records: list[dict[str, Any]],
    *,
    split: str,
    mode: RetrievalMode,
    embedder: Embedder | None = None,
    field_queries: dict[str, str] | None = None,
) -> RetrievalEvalSummary:
    """Measure Recall@1, Recall@3, Recall@5, and MRR on all present ground-truth fields."""
    queries = field_queries or RENTAL_FIELD_DESCRIPTIONS
    retriever = HybridRetriever(embedder=embedder or HashingEmbedder())

    total_q = 0
    hits_1 = 0
    hits_3 = 0
    hits_5 = 0
    rr_sum = 0.0

    for rec in records:
        doc = DocumentRecord(doc_id=rec["doc_id"], domain=rec["domain"], text=rec["text"])
        chunks = chunk_document(doc)
        retriever.index_chunks(doc.doc_id, chunks)

        for field_name, gt_entry in rec["ground_truth"].items():
            if gt_entry["status"] != "found":
                continue
            total_q += 1
            query_text = f"{field_name.replace('_', ' ')} {queries.get(field_name, '')}"
            results = retriever.retrieve(doc.doc_id, query_text, top_k=5, mode=mode)

            first_match_rank: int | None = None
            for rank, hit in enumerate(results, start=1):
                if _hit_matches_gt(hit.chunk, gt_entry):
                    first_match_rank = rank
                    break

            if first_match_rank is not None:
                rr_sum += 1.0 / first_match_rank
                if first_match_rank <= 1:
                    hits_1 += 1
                if first_match_rank <= 3:
                    hits_3 += 1
                if first_match_rank <= 5:
                    hits_5 += 1

    def rate(n: int) -> float:
        return round(n / total_q, 4) if total_q else 0.0

    return RetrievalEvalSummary(
        mode=mode,
        split=split,
        num_queries=total_q,
        recall_at_1=rate(hits_1),
        recall_at_3=rate(hits_3),
        recall_at_5=rate(hits_5),
        mrr=round(rr_sum / total_q, 4) if total_q else 0.0,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate dense vs BM25 vs hybrid retrieval.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--split", choices=["dev", "test", "public_samples"], default="dev")
    args = parser.parse_args()

    records = load_split_records(args.data_dir, args.split)
    for mode in ("dense", "bm25", "hybrid"):
        summary = evaluate_retrieval(records, split=args.split, mode=mode)  # type: ignore[arg-type]
        print(summary.model_dump_json())


if __name__ == "__main__":
    main()
