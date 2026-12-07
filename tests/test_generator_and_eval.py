"""Tests for synthetic data generator, baseline extractor, and evaluation metrics."""

from __future__ import annotations

import json
from pathlib import Path

from docverify.core.baseline import BaselineExtractor
from docverify.core.llm import LLMClient
from docverify.core.schemas import DocumentRecord
from docverify.domains.rental.validators import RENTAL_DOMAIN
from docverify.eval.generator import generate_dataset, load_split_records
from docverify.eval.metrics import evaluate_predictions
from docverify.eval.runner import run_baseline_eval


def test_generate_dataset_creates_splits_with_grounded_gt(tmp_path: Path) -> None:
    counts = generate_dataset(tmp_path, dev_count=12, test_count=6, seed=101)
    assert counts == {"dev": 12, "test": 6, "public_samples": 6}

    dev_records = load_split_records(tmp_path, "dev")
    test_records = load_split_records(tmp_path, "test")
    pub_records = load_split_records(tmp_path, "public_samples")

    assert len(dev_records) == 12
    assert len(test_records) == 6
    assert len(pub_records) == 6
    assert {r["doc_id"] for r in dev_records}.isdisjoint({r["doc_id"] for r in test_records})

    for rec in dev_records + test_records:
        for _fname, gt in rec["ground_truth"].items():
            if gt["status"] == "found":
                assert gt["evidence_quote"] in rec["text"]


def test_evaluate_predictions_detects_hallucinations_and_abstentions() -> None:
    doc_text = (
        "Agreement between Aarav Rao (Landlord) and Meera Iyer (Tenant) for Flat 1, Pune.\n"
        "Monthly Rent: Rs. 20,000/-.\n"
    )
    records = [
        {
            "doc_id": "sample_1",
            "domain": "rental",
            "noise_tags": ["missing_fields"],
            "text": doc_text,
            "ground_truth": {
                name: (
                    {"status": "found", "value": 20000, "evidence_quote": "Monthly Rent: Rs. 20,000/-."}
                    if name == "monthly_rent_inr"
                    else {"status": "not_found", "value": None, "evidence_quote": None}
                )
                for name in RENTAL_DOMAIN.field_names
            },
        }
    ]

    # Mock LLM returns correct rent WITH quote, PLUS a hallucinated lock_in_months!
    def mock_llm(_sys: str, _usr: str) -> str:
        return json.dumps(
            {
                "fields": {
                    "monthly_rent_inr": {
                        "status": "found",
                        "value": "Rs. 20,000/-",
                        "evidence_quote": "Monthly Rent: Rs. 20,000/-.",
                        "confidence": 0.95,
                    },
                    "lock_in_months": {
                        "status": "found",
                        "value": 6,
                        "evidence_quote": "Lock-in period of 6 months.",
                        "confidence": 0.8,
                    },
                }
            }
        )

    extractor = BaselineExtractor(
        llm_client=LLMClient(provider="mock", mock_fn=mock_llm),
        domain=RENTAL_DOMAIN,
    )
    pred = extractor.extract(DocumentRecord(doc_id="sample_1", domain="rental", text=doc_text))
    report = evaluate_predictions(
        run_name="unit_test",
        split="dev",
        records=records,
        predictions=[pred],
        domain=RENTAL_DOMAIN,
    )

    assert report.exact_match == 1.0
    assert report.grounding_rate == 0.5
    assert report.hallucination_rate == 0.5
    assert report.abstention_precision == 1.0
    assert report.abstention_recall < 1.0
    assert any(f.failure_type == "false_positive_on_absent" for f in report.failures)


def test_end_to_end_mock_baseline_runner(tmp_path: Path) -> None:
    generate_dataset(tmp_path, dev_count=8, test_count=4, seed=7)
    runs_dir = tmp_path / "runs"
    reports_dir = tmp_path / "reports"
    report = run_baseline_eval(
        data_dir=tmp_path,
        split="dev",
        provider="mock",
        run_name="test_mock_run",
        runs_dir=runs_dir,
        reports_dir=reports_dir,
    )
    assert report.num_docs == 8
    assert (runs_dir / "test_mock_run.json").exists()
    assert (reports_dir / "test_mock_run.md").exists()
