"""Tests for ablations, KMeans failure clustering, and CI quality gate."""

from __future__ import annotations

from pathlib import Path

from docverify.eval.ablations import run_ablation_suite
from docverify.eval.ci_gate import check_quality_gate
from docverify.eval.error_analysis import cluster_failures, write_error_analysis_report
from docverify.eval.generator import generate_dataset


def test_ablation_clustering_and_ci_gate(tmp_path: Path) -> None:
    generate_dataset(tmp_path, dev_count=10, test_count=4, seed=17)

    runs_dir = tmp_path / "runs"
    reports_dir = tmp_path / "reports"
    assets_dir = tmp_path / "assets"

    payload = run_ablation_suite(
        data_dir=tmp_path,
        split="dev",
        provider="mock",
        limit=10,
        runs_dir=runs_dir,
        reports_dir=reports_dir,
        assets_dir=assets_dir,
    )
    assert (runs_dir / "ablations.json").exists()
    assert (reports_dir / "ablations.md").exists()
    assert (assets_dir / "ablation_comparison.png").exists()

    by_name = {r["run_name"]: r for r in payload["pipeline"]}
    assert by_name["pipeline_hybrid_full"]["f1"] >= by_name["baseline_single_call"]["f1"]
    assert by_name["pipeline_hybrid_full"]["grounding_rate"] >= 0.95

    out_md = tmp_path / "ERROR_ANALYSIS.md"
    clusters = write_error_analysis_report(
        ablations_json_path=runs_dir / "ablations.json",
        out_md_path=out_md,
        chart_path=assets_dir / "failure_clusters.png",
    )
    assert out_md.exists()
    assert (assets_dir / "failure_clusters.png").exists()
    assert len(clusters) >= 1

    assert cluster_failures([]) == []

    ok, msg = check_quality_gate(data_dir=tmp_path, split="dev", limit=10)
    assert ok, msg
