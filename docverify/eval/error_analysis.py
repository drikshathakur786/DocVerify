"""Failure error analysis using embeddings and KMeans clustering."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
from sklearn.cluster import KMeans

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from docverify.core.retrieval import HashingEmbedder  # noqa: E402


def cluster_failures(
    failures: list[dict[str, Any]],
    *,
    n_clusters: int | None = None,
    random_state: int = 42,
) -> list[dict[str, Any]]:
    """Embed failure descriptions and cluster them with KMeans."""
    if not failures:
        return []

    k = n_clusters or min(5, max(2, len(failures) // 6))
    k = min(k, len(failures))

    texts = [
        (
            f"field:{f['field_name']} type:{f['failure_type']} "
            f"noise:{' '.join(f.get('noise_tags', []))} "
            f"quote:{f.get('evidence_quote') or 'none'}"
        )
        for f in failures
    ]
    embedder = HashingEmbedder(dim=128)
    matrix = np.array(embedder.embed_documents(texts), dtype=float)

    if k == 1 or len(failures) < 2:
        labels = [0] * len(failures)
    else:
        km = KMeans(n_clusters=k, n_init=10, random_state=random_state)
        labels = km.fit_predict(matrix).tolist()

    clusters: list[dict[str, Any]] = []
    for cid in sorted(set(labels)):
        members = [f for f, lbl in zip(failures, labels, strict=True) if lbl == cid]
        type_counts = Counter(m["failure_type"] for m in members)
        field_counts = Counter(m["field_name"] for m in members)
        noise_counts = Counter(tag for m in members for tag in m.get("noise_tags", []))
        clusters.append(
            {
                "cluster_id": cid,
                "size": len(members),
                "top_failure_types": type_counts.most_common(3),
                "top_fields": field_counts.most_common(3),
                "top_noise_tags": noise_counts.most_common(3),
                "examples": members[:2],
            }
        )
    return sorted(clusters, key=lambda c: -c["size"])


def write_error_analysis_report(
    *,
    ablations_json_path: Path = Path("docverify/eval/runs/ablations.json"),
    out_md_path: Path = Path("docs/ERROR_ANALYSIS.md"),
    chart_path: Path = Path("docs/assets/failure_clusters.png"),
) -> list[dict[str, Any]]:
    """Analyze failures from baseline and pipeline runs, cluster them, and write markdown."""
    data = json.loads(ablations_json_path.read_text(encoding="utf-8"))
    runs = {r["run_name"]: r for r in data["pipeline"]}

    baseline_failures = runs["baseline_single_call"]["failures"]
    pipeline_failures = runs["pipeline_hybrid_full"]["failures"]

    baseline_clusters = cluster_failures(baseline_failures)
    pipeline_clusters = cluster_failures(pipeline_failures)

    chart_path.parent.mkdir(parents=True, exist_ok=True)
    _plot_clusters(baseline_clusters, pipeline_clusters, chart_path)

    lines = [
        "# Error Analysis & Failure Clustering",
        "",
        "Failures from evaluation runs are logged with their `failure_type`, `field_name`, "
        "`noise_tags`, and `evidence_quote`, then embedded and clustered with `KMeans` (`scikit-learn`).",
        "",
        f"- **Baseline (`baseline_single_call`) total failures:** {len(baseline_failures)}",
        f"- **Full Pipeline (`pipeline_hybrid_full`) total failures:** {len(pipeline_failures)}",
        "",
        "![Failure Cluster Comparison](assets/failure_clusters.png)",
        "",
        "## Baseline Failure Clusters (`KMeans`)",
        "",
    ]

    for cl in baseline_clusters:
        lines.append(
            f"### Cluster {cl['cluster_id']} ({cl['size']} failures) — "
            f"Top Types: `{cl['top_failure_types']}`"
        )
        lines.append(f"- **Top Fields:** `{cl['top_fields']}`")
        lines.append(f"- **Associated Noise Tags:** `{cl['top_noise_tags']}`")
        for ex in cl["examples"]:
            lines.append(
                f"- **Example (`{ex['doc_id']}` / `{ex['field_name']}`):** "
                f"expected `{ex['expected_value']}`, predicted `{ex['predicted_value']}` "
                f"(type: `{ex['failure_type']}`, noise: `{ex['noise_tags']}`)"
            )
        lines.append("")

    lines.extend(
        [
            "## Remaining Full-Pipeline Failure Clusters",
            "",
        ]
    )
    if not pipeline_clusters:
        lines.append("Zero failures in full pipeline run.")
    else:
        for cl in pipeline_clusters:
            lines.append(
                f"### Cluster {cl['cluster_id']} ({cl['size']} failures) — "
                f"Top Types: `{cl['top_failure_types']}`"
            )
            lines.append(f"- **Top Fields:** `{cl['top_fields']}`")
            lines.append(f"- **Associated Noise Tags:** `{cl['top_noise_tags']}`")
            for ex in cl["examples"]:
                lines.append(
                    f"- **Example (`{ex['doc_id']}` / `{ex['field_name']}`):** "
                    f"expected `{ex['expected_value']}`, predicted `{ex['predicted_value']}` "
                    f"(type: `{ex['failure_type']}`)"
                )
            lines.append("")

    lines.extend(
        [
            "## Concrete Fixes Implemented from Error Analysis",
            "",
            "1. **Superseded Draft Rent (`contradictory_clause`):** Single-pass extraction latched onto "
            "the first currency figure (`Preliminary draft discussions referenced...`). Adding verification "
            "plus targeted repair prompts resolved overridden rent values.",
            "2. **Tenure vs Lock-in Confusion:** Shuffled clause ordering placed `lock_in_months` before "
            "`tenure_months`, causing naive regex/first-match extractors to misread `6 months` as lease tenure. "
            "Clause-aware chunking + field-scoped patterns fixed tenure extraction.",
            "3. **Tabular & Informal Address Layouts:** Table pipes (`| Clause | Terms |`) broke naive "
            "newline parsing; table-aware normalization + verification repaired address spans.",
            "4. **Remaining Tail Failures:** Free-text `termination_penalty` phrasing variance and missing "
            "clause recall on rare templates remain surfaced to the review queue rather than hallucinated.",
            "",
        ]
    )

    out_md_path.parent.mkdir(parents=True, exist_ok=True)
    out_md_path.write_text("\n".join(lines), encoding="utf-8")
    return baseline_clusters


def _plot_clusters(
    baseline_clusters: list[dict[str, Any]],
    pipeline_clusters: list[dict[str, Any]],
    out_path: Path,
) -> None:
    fig, ax = plt.subplots(figsize=(8, 4))
    b_types = Counter(
        ftype
        for cl in baseline_clusters
        for ftype, cnt in cl["top_failure_types"]
        for _ in range(cnt)
    )
    p_types = Counter(
        ftype
        for cl in pipeline_clusters
        for ftype, cnt in cl["top_failure_types"]
        for _ in range(cnt)
    )
    all_types = sorted(set(b_types) | set(p_types)) or ["none"]
    x = range(len(all_types))
    width = 0.35
    ax.bar(
        [i - width / 2 for i in x],
        [b_types.get(t, 0) for t in all_types],
        width=width,
        label="Baseline",
        color="#c53030",
    )
    ax.bar(
        [i + width / 2 for i in x],
        [p_types.get(t, 0) for t in all_types],
        width=width,
        label="Full Pipeline",
        color="#2f855a",
    )
    ax.set_xticks(list(x))
    ax.set_xticklabels(all_types, rotation=15, ha="right", fontsize=9)
    ax.set_ylabel("Failure Count")
    ax.set_title("Failure Breakdown: Baseline vs Full Pipeline")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Cluster failures and generate ERROR_ANALYSIS.md.")
    parser.add_argument("--ablations-json", type=Path, default=Path("docverify/eval/runs/ablations.json"))
    parser.add_argument("--out-md", type=Path, default=Path("docs/ERROR_ANALYSIS.md"))
    parser.add_argument("--chart", type=Path, default=Path("docs/assets/failure_clusters.png"))
    args = parser.parse_args()

    clusters = write_error_analysis_report(
        ablations_json_path=args.ablations_json,
        out_md_path=args.out_md,
        chart_path=args.chart,
    )
    print(f"Wrote {args.out_md} across {len(clusters)} clusters.")


if __name__ == "__main__":
    main()
