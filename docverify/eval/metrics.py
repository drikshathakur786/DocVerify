"""Evaluation metrics: exact match, F1, grounding, hallucination, abstention, latency/cost."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from statistics import mean
from typing import Any

from pydantic import BaseModel, Field

from docverify.core.domain import DomainSpec
from docverify.core.schemas import ExtractionResult


class FailureRecord(BaseModel):
    """Structured failure instance logged for error analysis and clustering."""

    doc_id: str
    field_name: str
    failure_type: str
    expected_status: str
    expected_value: Any
    predicted_status: str
    predicted_value: Any
    evidence_quote: str | None = None
    noise_tags: list[str] = Field(default_factory=list)


class FieldMetricSummary(BaseModel):
    """Per-field precision, recall, F1, exact match, and grounding breakdown."""

    field_name: str
    support: int
    tp: int
    fp: int
    fn: int
    tn: int
    precision: float
    recall: float
    f1: float
    exact_match: float
    grounding_rate: float


class EvalReport(BaseModel):
    """Aggregate evaluation report across a dataset split."""

    run_name: str
    split: str
    provider: str
    model: str
    num_docs: int
    precision: float
    recall: float
    f1: float
    exact_match: float
    overall_accuracy: float
    grounding_rate: float
    hallucination_rate: float
    abstention_precision: float
    abstention_recall: float
    mean_latency_ms: float
    p95_latency_ms: float
    mean_cost_usd: float
    total_cost_usd: float
    per_field: list[FieldMetricSummary]
    failures: list[FailureRecord]


@dataclass
class _Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    tn: int = 0
    pred_found: int = 0
    grounded_pred: int = 0
    hallucinated_pred: int = 0
    abs_tp: int = 0
    abs_fp: int = 0
    abs_fn: int = 0


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _token_f1(pred_str: str, gold_str: str) -> float:
    pred_tokens = re.findall(r"[a-z0-9]+", pred_str.lower())
    gold_tokens = re.findall(r"[a-z0-9]+", gold_str.lower())
    if not pred_tokens or not gold_tokens:
        return float(pred_tokens == gold_tokens)
    pred_counts: dict[str, int] = defaultdict(int)
    gold_counts: dict[str, int] = defaultdict(int)
    for tok in pred_tokens:
        pred_counts[tok] += 1
    for tok in gold_tokens:
        gold_counts[tok] += 1
    overlap = sum(min(pred_counts[t], gold_counts[t]) for t in pred_counts)
    if overlap == 0:
        return 0.0
    p = overlap / len(pred_tokens)
    r = overlap / len(gold_tokens)
    return 2 * p * r / (p + r)


def values_match(field_name: str, pred_val: Any, gold_val: Any, domain: DomainSpec) -> bool:
    """Compare predicted and ground-truth values after domain normalization."""
    norm_pred = domain.normalize_value(field_name, pred_val)
    norm_gold = domain.normalize_value(field_name, gold_val)
    if norm_pred == norm_gold:
        return True
    if isinstance(norm_pred, (int, float)) and isinstance(norm_gold, (int, float)):
        return abs(float(norm_pred) - float(norm_gold)) < 1e-6
    if isinstance(norm_pred, str) and isinstance(norm_gold, str):
        if norm_pred.lower() == norm_gold.lower():
            return True
        if field_name == "termination_penalty":
            return _token_f1(norm_pred, norm_gold) >= 0.6
    return False


def is_quote_grounded(quote: str | None, source_text: str) -> bool:
    """Check whether `quote` appears verbatim (or whitespace-normalized) in `source_text`."""
    if not quote or len(quote.strip()) < 3:
        return False
    if quote in source_text:
        return True
    return _normalize_whitespace(quote).lower() in _normalize_whitespace(source_text).lower()


def _safe_div(num: float, den: float) -> float:
    return round(num / den, 4) if den > 0 else 0.0


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(0.95 * (len(ordered) - 1)))
    return round(ordered[idx], 2)


def evaluate_predictions(
    *,
    run_name: str,
    split: str,
    records: list[dict[str, Any]],
    predictions: list[ExtractionResult],
    domain: DomainSpec,
) -> EvalReport:
    """Compute field-level extraction, grounding, abstention, and cost metrics."""
    if len(records) != len(predictions):
        raise ValueError("records and predictions must have identical lengths")

    total = _Counts()
    by_field: dict[str, _Counts] = {name: _Counts() for name in domain.field_names}
    failures: list[FailureRecord] = []

    for rec, pred in zip(records, predictions, strict=True):
        doc_text = rec["text"]
        gt_map = rec["ground_truth"]
        noise_tags = rec.get("noise_tags", [])

        for fname in domain.field_names:
            gt_entry = gt_map[fname]
            gt_status = gt_entry["status"]
            gt_val = gt_entry["value"]

            pred_res = pred.fields.get(fname)
            pred_status = pred_res.status if pred_res else "not_found"
            pred_val = pred_res.value if pred_res else None
            quote = pred_res.evidence_quote if pred_res else None

            fc = by_field[fname]

            if pred_status == "found":
                total.pred_found += 1
                fc.pred_found += 1
                grounded = is_quote_grounded(quote, doc_text)
                if grounded:
                    total.grounded_pred += 1
                    fc.grounded_pred += 1

                if gt_status == "found" and values_match(fname, pred_val, gt_val, domain):
                    total.tp += 1
                    fc.tp += 1
                    if not grounded:
                        total.hallucinated_pred += 1
                        fc.hallucinated_pred += 1
                        failures.append(
                            FailureRecord(
                                doc_id=rec["doc_id"],
                                field_name=fname,
                                failure_type="ungrounded_quote",
                                expected_status=gt_status,
                                expected_value=gt_val,
                                predicted_status=pred_status,
                                predicted_value=pred_val,
                                evidence_quote=quote,
                                noise_tags=noise_tags,
                            )
                        )
                else:
                    total.fp += 1
                    fc.fp += 1
                    if gt_status == "found":
                        total.fn += 1
                        fc.fn += 1
                        ftype = "wrong_value_ungrounded" if not grounded else "wrong_value"
                    else:
                        total.abs_fn += 1
                        fc.abs_fn += 1
                        ftype = "false_positive_on_absent"
                    if not grounded or gt_status == "not_found":
                        total.hallucinated_pred += 1
                        fc.hallucinated_pred += 1
                    failures.append(
                        FailureRecord(
                            doc_id=rec["doc_id"],
                            field_name=fname,
                            failure_type=ftype,
                            expected_status=gt_status,
                            expected_value=gt_val,
                            predicted_status=pred_status,
                            predicted_value=pred_val,
                            evidence_quote=quote,
                            noise_tags=noise_tags,
                        )
                    )
            else:
                if gt_status == "not_found":
                    total.tn += 1
                    fc.tn += 1
                    total.abs_tp += 1
                    fc.abs_tp += 1
                else:
                    total.fn += 1
                    fc.fn += 1
                    total.abs_fp += 1
                    fc.abs_fp += 1
                    failures.append(
                        FailureRecord(
                            doc_id=rec["doc_id"],
                            field_name=fname,
                            failure_type="missed_field",
                            expected_status=gt_status,
                            expected_value=gt_val,
                            predicted_status=pred_status,
                            predicted_value=pred_val,
                            evidence_quote=quote,
                            noise_tags=noise_tags,
                        )
                    )

    precision = _safe_div(total.tp, total.tp + total.fp)
    recall = _safe_div(total.tp, total.tp + total.fn)
    f1 = _safe_div(2 * precision * recall, precision + recall)
    support = total.tp + total.fn
    exact_match = _safe_div(total.tp, support)
    overall_accuracy = _safe_div(total.tp + total.tn, total.tp + total.tn + total.fp + total.fn)

    per_field_summaries: list[FieldMetricSummary] = []
    for fname in domain.field_names:
        fc = by_field[fname]
        fp_val = _safe_div(fc.tp, fc.tp + fc.fp)
        fr_val = _safe_div(fc.tp, fc.tp + fc.fn)
        ff1 = _safe_div(2 * fp_val * fr_val, fp_val + fr_val)
        fsup = fc.tp + fc.fn
        per_field_summaries.append(
            FieldMetricSummary(
                field_name=fname,
                support=fsup,
                tp=fc.tp,
                fp=fc.fp,
                fn=fc.fn,
                tn=fc.tn,
                precision=fp_val,
                recall=fr_val,
                f1=ff1,
                exact_match=_safe_div(fc.tp, fsup),
                grounding_rate=_safe_div(fc.grounded_pred, fc.pred_found),
            )
        )

    latencies = [p.metrics.latency_ms for p in predictions]
    costs = [p.metrics.cost_usd for p in predictions]
    provider = predictions[0].metrics.provider if predictions else "unknown"
    model = predictions[0].metrics.model if predictions else "unknown"

    return EvalReport(
        run_name=run_name,
        split=split,
        provider=provider,
        model=model,
        num_docs=len(records),
        precision=precision,
        recall=recall,
        f1=f1,
        exact_match=exact_match,
        overall_accuracy=overall_accuracy,
        grounding_rate=_safe_div(total.grounded_pred, total.pred_found),
        hallucination_rate=_safe_div(total.hallucinated_pred, total.pred_found),
        abstention_precision=_safe_div(total.abs_tp, total.abs_tp + total.abs_fp),
        abstention_recall=_safe_div(total.abs_tp, total.abs_tp + total.abs_fn),
        mean_latency_ms=round(mean(latencies), 2) if latencies else 0.0,
        p95_latency_ms=_p95(latencies),
        mean_cost_usd=round(mean(costs), 6) if costs else 0.0,
        total_cost_usd=round(sum(costs), 6),
        per_field=per_field_summaries,
        failures=failures,
    )
