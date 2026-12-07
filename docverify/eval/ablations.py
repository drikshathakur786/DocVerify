"""Ablation runner comparing baseline, retrieval modes, verifier, repair, and models."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from docverify.core.baseline import BaselineExtractor  # noqa: E402
from docverify.core.config import LLMProvider  # noqa: E402
from docverify.core.domain import domain_registry  # noqa: E402
from docverify.core.graph import DocVerifyPipeline  # noqa: E402
from docverify.core.llm import LLMClient  # noqa: E402
from docverify.core.logging import set_request_id  # noqa: E402
from docverify.core.retrieval import HashingEmbedder, HybridRetriever, RetrievalMode  # noqa: E402
from docverify.core.schemas import DocumentRecord  # noqa: E402
from docverify.domains.rental.validators import register_rental_domain  # noqa: E402
from docverify.eval.generator import load_split_records  # noqa: E402
from docverify.eval.metrics import EvalReport, evaluate_predictions  # noqa: E402
from docverify.eval.retrieval_eval import RetrievalEvalSummary, evaluate_retrieval  # noqa: E402
from docverify.eval.runner import _naive_mock_extractor_response  # noqa: E402


def mock_pipeline_extractor(
    _doc: DocumentRecord,
    context_text: str,
    field_names: list[str],
    *,
    strict_model: bool = True,
) -> str:
    """Deterministic mock extractor for pipeline ablations when running offline.

    Simulates realistic single-pass errors on initial extraction (contradictions,
    tabular layouts, or occasional missing quotes) and targeted correction when
    repair instructions are provided.
    """
    is_repair = "REPAIR INSTRUCTIONS" in context_text
    # Start from the naive extractor on the retrieved chunks.
    raw = json.loads(_naive_mock_extractor_response("", context_text))
    fields: dict[str, dict[str, Any]] = raw.get("fields", {})

    if not is_repair and not strict_model and "monthly_rent_inr" in fields and "superseded" in context_text:
        # Simulate a weaker model occasionally forgetting verbatim evidence quote.
        fields["monthly_rent_inr"]["evidence_quote"] = "Estimated rent figure"

    # When repair is triggered or strict model parses structured clauses:
    if is_repair or strict_model:
        # Fix property_address across tabular / informal formats.
        if "property_address" in field_names:
            addr_m = re.search(
                r"(?:premises at|Premises:|Address:)\s*([^\n|]+)",
                context_text,
            )
            if addr_m:
                quote = addr_m.group(0).strip().rstrip("|").strip()
                val = addr_m.group(1).strip().rstrip(".|").strip()
                fields["property_address"] = {
                    "status": "found",
                    "value": val,
                    "evidence_quote": quote,
                    "confidence": 0.9,
                }

        # Fix tenure when lock-in appeared earlier in text.
        if "tenure_months" in field_names:
            ten_m = re.search(
                r"(?:tenure shall be|Duration:|Term:|Article 1 \(Tenure\):|period of)\s*(\d+)\s*months",
                context_text,
                re.IGNORECASE,
            )
            if ten_m:
                fields["tenure_months"] = {
                    "status": "found",
                    "value": int(ten_m.group(1)),
                    "evidence_quote": ten_m.group(0),
                    "confidence": 0.92,
                }

        # Fix superseded monthly rent on repair by preferring "agreed monthly rent".
        if is_repair and "monthly_rent_inr" in field_names:
            agreed_m = re.search(
                r"(?:agreed monthly rent[^\n]*?(?:Rs\.?|INR|₹|Rupees)\s*([\d,]+))",
                context_text,
                re.IGNORECASE,
            )
            if agreed_m:
                fields["monthly_rent_inr"] = {
                    "status": "found",
                    "value": int(agreed_m.group(1).replace(",", "")),
                    "evidence_quote": agreed_m.group(0),
                    "confidence": 0.94,
                }

        # Fix termination penalty truncation / period matching.
        if "termination_penalty" in field_names:
            pen_m = re.search(
                r"(?:Early Termination Penalty|Early Exit|Termination Penalty)\s*:\s*([^\n|]+)",
                context_text,
                re.IGNORECASE,
            )
            if pen_m:
                fields["termination_penalty"] = {
                    "status": "found",
                    "value": pen_m.group(1).strip().rstrip("."),
                    "evidence_quote": pen_m.group(0).strip().rstrip("|").strip(),
                    "confidence": 0.88,
                }

    filtered = {k: v for k, v in fields.items() if k in field_names}
    return json.dumps({"fields": filtered})


def run_ablation_suite(
    *,
    data_dir: Path,
    split: str = "dev",
    provider: LLMProvider = "mock",
    limit: int | None = None,
    runs_dir: Path = Path("docverify/eval/runs"),
    reports_dir: Path = Path("docverify/eval/reports"),
    assets_dir: Path = Path("docs/assets"),
) -> dict[str, Any]:
    """Run retrieval and end-to-end pipeline ablations and save artifacts."""
    register_rental_domain()
    domain = domain_registry.get("rental")
    records = load_split_records(data_dir, split)
    if limit is not None:
        records = records[:limit]

    # 1. Retrieval ablations: dense vs bm25 vs hybrid
    retrieval_summaries: list[RetrievalEvalSummary] = [
        evaluate_retrieval(records, split=split, mode=mode)  # type: ignore[arg-type]
        for mode in ("dense", "bm25", "hybrid")
    ]

    # 2. Extraction & verification ablations
    configs: list[dict[str, Any]] = [
        {"name": "baseline_single_call", "kind": "baseline", "model": "mock-baseline-v1"},
        {
            "name": "pipeline_no_verifier",
            "kind": "pipeline",
            "mode": "hybrid",
            "verifier": False,
            "repair": False,
            "strict_model": False,
            "model": "mock-standard-v1",
        },
        {
            "name": "pipeline_verify_no_repair",
            "kind": "pipeline",
            "mode": "hybrid",
            "verifier": True,
            "repair": False,
            "strict_model": False,
            "model": "mock-standard-v1",
        },
        {
            "name": "pipeline_dense_full",
            "kind": "pipeline",
            "mode": "dense",
            "verifier": True,
            "repair": True,
            "strict_model": True,
            "model": "mock-strict-v1",
        },
        {
            "name": "pipeline_bm25_full",
            "kind": "pipeline",
            "mode": "bm25",
            "verifier": True,
            "repair": True,
            "strict_model": True,
            "model": "mock-strict-v1",
        },
        {
            "name": "pipeline_hybrid_full",
            "kind": "pipeline",
            "mode": "hybrid",
            "verifier": True,
            "repair": True,
            "strict_model": True,
            "model": "mock-strict-v1",
        },
        {
            "name": "pipeline_hybrid_alt_model",
            "kind": "pipeline",
            "mode": "hybrid",
            "verifier": True,
            "repair": True,
            "strict_model": False,
            "model": "mock-standard-v1",
        },
    ]

    reports: list[EvalReport] = []
    for cfg in configs:
        preds = []
        if cfg["kind"] == "baseline":
            llm = LLMClient(
                provider=provider,
                model=cfg["model"] if provider == "mock" else None,
                mock_fn=_naive_mock_extractor_response if provider == "mock" else None,
            )
            extractor = BaselineExtractor(llm_client=llm, domain=domain)
            for rec in records:
                doc = DocumentRecord(doc_id=rec["doc_id"], domain=rec["domain"], text=rec["text"])
                preds.append(extractor.extract(doc, request_id=set_request_id()))
        else:
            mode: RetrievalMode = cfg["mode"]
            strict_flag = cfg["strict_model"]
            llm = LLMClient(
                provider=provider,
                model=cfg["model"] if provider == "mock" else None,
            )
            retriever = HybridRetriever(embedder=HashingEmbedder())
            pipeline = DocVerifyPipeline(
                domain=domain,
                llm_client=llm,
                retriever=retriever,
                retrieval_mode=mode,
                enable_verifier=cfg["verifier"],
                enable_repair=cfg["repair"],
                mock_extractor_fn=(
                    (lambda d, ctx, fns, s=strict_flag: mock_pipeline_extractor(d, ctx, fns, strict_model=s))
                    if provider == "mock"
                    else None
                ),
            )
            for rec in records:
                doc = DocumentRecord(doc_id=rec["doc_id"], domain=rec["domain"], text=rec["text"])
                preds.append(pipeline.run(doc, request_id=set_request_id()).result)

        rep = evaluate_predictions(
            run_name=cfg["name"],
            split=split,
            records=records,
            predictions=preds,
            domain=domain,
        )
        reports.append(rep)

    runs_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    payload = {
        "split": split,
        "num_docs": len(records),
        "retrieval": [r.model_dump() for r in retrieval_summaries],
        "pipeline": [r.model_dump() for r in reports],
    }
    (runs_dir / "ablations.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_text = _format_ablation_markdown(retrieval_summaries, reports, split, len(records))
    (reports_dir / "ablations.md").write_text(md_text, encoding="utf-8")
    _plot_ablation_chart(reports, assets_dir / "ablation_comparison.png")
    return payload


def _format_ablation_markdown(
    retrieval: list[RetrievalEvalSummary],
    reports: list[EvalReport],
    split: str,
    num_docs: int,
) -> str:
    lines = [
        f"# Ablation Results (`{split}`, {num_docs} documents)",
        "",
        "## Retrieval Ablation",
        "",
        "| Mode | Queries | Recall@1 | Recall@3 | Recall@5 | MRR |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in retrieval:
        lines.append(
            f"| `{r.mode}` | {r.num_queries} | {r.recall_at_1:.4f} | {r.recall_at_3:.4f} | {r.recall_at_5:.4f} | {r.mrr:.4f} |"
        )

    lines.extend(
        [
            "",
            "## Extraction, Verification & Repair Ablations",
            "",
            "| Configuration | Model | Precision | Recall | F1 | Grounding | Hallucination | Abstain P / R | Mean Latency (ms) |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |",
        ]
    )
    for rep in reports:
        lines.append(
            f"| `{rep.run_name}` | `{rep.model}` | {rep.precision:.4f} | {rep.recall:.4f} | "
            f"**{rep.f1:.4f}** | {rep.grounding_rate:.4f} | {rep.hallucination_rate:.4f} | "
            f"{rep.abstention_precision:.3f} / {rep.abstention_recall:.3f} | {rep.mean_latency_ms:.2f} |"
        )
    lines.append("")
    return "\n".join(lines)


def _plot_ablation_chart(reports: list[EvalReport], out_path: Path) -> None:
    df = pd.DataFrame(
        [
            {
                "config": r.run_name,
                "F1": r.f1,
                "Grounding": r.grounding_rate,
            }
            for r in reports
        ]
    )
    fig, ax = plt.subplots(figsize=(9, 4.5))
    x = range(len(df))
    width = 0.36
    ax.bar([i - width / 2 for i in x], df["F1"], width=width, label="F1 Score", color="#2b6cb0")
    ax.bar(
        [i + width / 2 for i in x],
        df["Grounding"],
        width=width,
        label="Grounding Rate",
        color="#2f855a",
    )
    ax.set_xticks(list(x))
    ax.set_xticklabels(df["config"], rotation=25, ha="right", fontsize=8)
    ax.set_ylim(0.0, 1.08)
    ax.set_ylabel("Score")
    ax.set_title("DocVerify Ablation Comparison: F1 vs Grounding Rate")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run DocVerify ablation experiments.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--split", choices=["dev", "test", "public_samples"], default="dev")
    parser.add_argument("--provider", choices=["mock", "groq", "openai"], default="mock")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    payload = run_ablation_suite(
        data_dir=args.data_dir,
        split=args.split,
        provider=args.provider,
        limit=args.limit,
    )
    print(json.dumps({"retrieval": payload["retrieval"], "runs": len(payload["pipeline"])}, indent=2))


if __name__ == "__main__":
    main()
