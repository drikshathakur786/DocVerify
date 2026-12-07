"""CI quality gate ensuring F1 and grounding rate stay above thresholds."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from docverify.core.domain import domain_registry
from docverify.core.graph import DocVerifyPipeline
from docverify.core.llm import LLMClient
from docverify.core.logging import set_request_id
from docverify.core.retrieval import HashingEmbedder, HybridRetriever
from docverify.core.schemas import DocumentRecord
from docverify.domains.rental.validators import register_rental_domain
from docverify.eval.ablations import mock_pipeline_extractor
from docverify.eval.generator import load_split_records
from docverify.eval.metrics import evaluate_predictions


def check_quality_gate(
    *,
    data_dir: Path = Path("data"),
    split: str = "dev",
    limit: int = 15,
    min_f1: float = 0.85,
    min_grounding: float = 0.98,
    max_hallucination: float = 0.02,
) -> tuple[bool, str]:
    """Run the full pipeline on an eval subset and verify quality thresholds."""
    register_rental_domain()
    domain = domain_registry.get("rental")
    records = load_split_records(data_dir, split)[:limit]

    llm = LLMClient(provider="mock")
    retriever = HybridRetriever(embedder=HashingEmbedder())
    pipeline = DocVerifyPipeline(
        domain=domain,
        llm_client=llm,
        retriever=retriever,
        mock_extractor_fn=lambda d, ctx, fns: mock_pipeline_extractor(d, ctx, fns, strict_model=True),
    )

    preds = [
        pipeline.run(
            DocumentRecord(doc_id=rec["doc_id"], domain=rec["domain"], text=rec["text"]),
            request_id=set_request_id(),
        ).result
        for rec in records
    ]
    report = evaluate_predictions(
        run_name="ci_gate",
        split=split,
        records=records,
        predictions=preds,
        domain=domain,
    )

    failures: list[str] = []
    if report.f1 < min_f1:
        failures.append(f"F1 {report.f1:.4f} < {min_f1:.4f}")
    if report.grounding_rate < min_grounding:
        failures.append(f"Grounding {report.grounding_rate:.4f} < {min_grounding:.4f}")
    if report.hallucination_rate > max_hallucination:
        failures.append(f"Hallucination {report.hallucination_rate:.4f} > {max_hallucination:.4f}")

    summary = (
        f"CI Gate ({len(records)} docs on {split}): "
        f"F1={report.f1:.4f}, Grounding={report.grounding_rate:.4f}, "
        f"Hallucination={report.hallucination_rate:.4f}"
    )
    if failures:
        return False, f"FAILED {summary} -> {'; '.join(failures)}"
    return True, f"PASSED {summary}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run DocVerify CI evaluation quality gate.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--split", default="dev")
    parser.add_argument("--limit", type=int, default=15)
    parser.add_argument("--min-f1", type=float, default=0.85)
    parser.add_argument("--min-grounding", type=float, default=0.98)
    parser.add_argument("--max-hallucination", type=float, default=0.02)
    args = parser.parse_args()

    ok, msg = check_quality_gate(
        data_dir=args.data_dir,
        split=args.split,
        limit=args.limit,
        min_f1=args.min_f1,
        min_grounding=args.min_grounding,
        max_hallucination=args.max_hallucination,
    )
    print(msg)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
