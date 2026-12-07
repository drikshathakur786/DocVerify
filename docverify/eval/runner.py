"""Evaluation runner CLI: executes extraction on a split and saves run/report files."""

from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from docverify.core.baseline import BaselineExtractor
from docverify.core.config import LLMProvider, get_settings
from docverify.core.domain import domain_registry
from docverify.core.llm import LLMClient
from docverify.core.logging import get_logger, set_request_id
from docverify.core.schemas import DocumentRecord
from docverify.domains.rental.validators import register_rental_domain
from docverify.eval.generator import load_split_records
from docverify.eval.metrics import EvalReport, evaluate_predictions

logger = get_logger(__name__)


def _naive_mock_extractor_response(_system_prompt: str, user_prompt: str) -> str:
    """Deterministic naive mock baseline simulating a fast single-pass extractor.

    Intentionally exhibits realistic baseline errors (e.g., picking distractor numbers,
    skipping superseded figures, or omitting quotes) so retrieval and verification gains are measurable
    offline when no API key is configured.
    """
    marker = "DOCUMENT TEXT:\n<<<\n"
    idx = user_prompt.find(marker)
    doc_text = user_prompt[idx + len(marker) :].rstrip(">\n ") if idx != -1 else user_prompt

    fields: dict[str, dict[str, Any]] = {}

    def set_found(name: str, val: Any, quote: str | None, conf: float = 0.75) -> None:
        fields[name] = {
            "status": "found",
            "value": val,
            "evidence_quote": quote,
            "confidence": conf,
        }

    party_m = re.search(
        r"between\s+([A-Z][A-Za-z\s]+?)\s*\((?:hereinafter|Licensor|Owner|Landlord).*?and\s+([A-Z][A-Za-z\s]+?)\s*\((?:hereinafter|Licensee|Tenant)",
        doc_text,
    )
    if party_m:
        set_found("landlord_name", party_m.group(1).strip(), party_m.group(0))
        set_found("tenant_name", party_m.group(2).strip(), party_m.group(0))

    addr_m = re.search(r"premises at\s+([^\n.|]+)", doc_text)
    if addr_m:
        set_found("property_address", addr_m.group(1).strip().rstrip("."), addr_m.group(0))

    # Naive regex picks the *first* Rs./INR/₹ number on the rent line (fails on superseded draft!).
    rent_line_m = re.search(
        r"(?:Monthly Rent|License Fee|monthly rent|monthly sum)[^\n]*?(?:Rs\.?|INR|₹|Rupees)\s*([\d,]+)",
        doc_text,
        re.IGNORECASE,
    )
    if rent_line_m:
        set_found(
            "monthly_rent_inr",
            int(rent_line_m.group(1).replace(",", "")),
            rent_line_m.group(0),
        )

    dep_m = re.search(
        r"(?:Security Deposit|Securty Depost|Deposit)[^\n]*?(?:Rs\.?|INR|₹|Rupees)\s*([\d,]+)",
        doc_text,
        re.IGNORECASE,
    )
    if dep_m:
        set_found(
            "security_deposit_inr",
            int(dep_m.group(1).replace(",", "")),
            dep_m.group(0),
        )

    ten_m = re.search(r"(\d+)\s*months", doc_text, re.IGNORECASE)
    if ten_m:
        set_found("tenure_months", int(ten_m.group(1)), ten_m.group(0))

    dates = re.findall(r"\b(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4}|\d{2}-\d{2}-\d{4}|\d{1,2}\s+[A-Za-z]+\s+\d{4})\b", doc_text)
    if len(dates) >= 2:
        set_found("lease_start_date", dates[0], dates[0])
        set_found("lease_end_date", dates[1], dates[1])

    lock_m = re.search(r"lock-in period of\s*(\d+)\s*months|lock-in(?:\s*period)?\s*(?:is|:)\s*(\d+)\s*months", doc_text, re.IGNORECASE)
    if lock_m:
        val = int(lock_m.group(1) or lock_m.group(2))
        set_found("lock_in_months", val, lock_m.group(0))

    notice_m = re.search(r"(\d+)\s*days\s*(?:prior\s*)?(?:written\s*)?notice|(\d+)\s*month\(s\)", doc_text, re.IGNORECASE)
    if notice_m:
        val = int(notice_m.group(1)) if notice_m.group(1) else int(notice_m.group(2)) * 30
        set_found("notice_period_days", val, notice_m.group(0))

    esc_m = re.search(r"(\d+(?:\.\d+)?)\s*%", doc_text)
    if esc_m and "50%" not in esc_m.group(0):
        set_found("rent_escalation_pct", float(esc_m.group(1)), esc_m.group(0))

    maint_m = re.search(r"[^\n]*?(?:Maintenance|Maintenence|maintenance)[^\n]*", doc_text)
    if maint_m:
        line = maint_m.group(0)
        low = line.lower()
        if "shared" in low or "equally" in low:
            set_found("maintenance_responsibility", "shared", line)
        elif "landlord" in low or "licensor" in low:
            set_found("maintenance_responsibility", "landlord", line)
        elif "tenant" in low or "licensee" in low:
            set_found("maintenance_responsibility", "tenant", line)

    pen_m = re.search(r"(?:Early Termination Penalty|Early Exit|Termination Penalty)\s*:\s*([^\n.]+)", doc_text, re.IGNORECASE)
    if pen_m:
        set_found("termination_penalty", pen_m.group(1).strip(), pen_m.group(0))

    return json.dumps({"fields": fields})


def format_report_markdown(report: EvalReport) -> str:
    """Render an `EvalReport` into a concise Markdown summary table."""
    lines = [
        f"# Evaluation Report: `{report.run_name}`",
        "",
        f"- **Split:** `{report.split}` ({report.num_docs} documents)",
        f"- **Provider / Model:** `{report.provider}` / `{report.model}`",
        f"- **Precision / Recall / F1:** {report.precision:.4f} / {report.recall:.4f} / **{report.f1:.4f}**",
        f"- **Exact Match (present fields):** {report.exact_match:.4f}",
        f"- **Overall Accuracy (incl. abstentions):** {report.overall_accuracy:.4f}",
        f"- **Grounding Rate:** {report.grounding_rate:.4f}",
        f"- **Hallucination Rate:** {report.hallucination_rate:.4f}",
        f"- **Abstention Precision / Recall:** {report.abstention_precision:.4f} / {report.abstention_recall:.4f}",
        f"- **Latency (mean / p95):** {report.mean_latency_ms:.2f} ms / {report.p95_latency_ms:.2f} ms",
        f"- **Cost (mean / total):** ${report.mean_cost_usd:.6f} / ${report.total_cost_usd:.6f}",
        f"- **Total Failures Logged:** {len(report.failures)}",
        "",
        "## Per-Field Breakdown",
        "",
        "| Field | Support | TP | FP | FN | TN | Precision | Recall | F1 | Grounding |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for pf in report.per_field:
        lines.append(
            f"| `{pf.field_name}` | {pf.support} | {pf.tp} | {pf.fp} | {pf.fn} | {pf.tn} | "
            f"{pf.precision:.3f} | {pf.recall:.3f} | {pf.f1:.3f} | {pf.grounding_rate:.3f} |"
        )
    lines.append("")
    return "\n".join(lines)


def run_baseline_eval(
    *,
    data_dir: Path,
    split: str,
    provider: LLMProvider,
    model: str | None = None,
    run_name: str | None = None,
    runs_dir: Path = Path("docverify/eval/runs"),
    reports_dir: Path = Path("docverify/eval/reports"),
) -> EvalReport:
    """Execute the single-call baseline extractor across `split` and save artifacts."""
    register_rental_domain()
    domain = domain_registry.get("rental")
    settings = get_settings()

    mock_fn = _naive_mock_extractor_response if provider == "mock" else None
    llm = LLMClient(settings=settings, provider=provider, model=model, mock_fn=mock_fn)
    extractor = BaselineExtractor(llm_client=llm, domain=domain)

    records = load_split_records(data_dir, split)
    predictions = []
    for rec in records:
        doc = DocumentRecord(doc_id=rec["doc_id"], domain=rec["domain"], text=rec["text"])
        predictions.append(extractor.extract(doc, request_id=set_request_id()))

    resolved_name = run_name or f"baseline_{provider}_{split}_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}"
    report = evaluate_predictions(
        run_name=resolved_name,
        split=split,
        records=records,
        predictions=predictions,
        domain=domain,
    )

    runs_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    (runs_dir / f"{resolved_name}.json").write_text(
        report.model_dump_json(indent=2), encoding="utf-8"
    )
    (reports_dir / f"{resolved_name}.md").write_text(
        format_report_markdown(report), encoding="utf-8"
    )

    logger.info(
        "Completed baseline evaluation",
        extra={
            "event": "eval_complete",
            "run_name": resolved_name,
            "split": split,
            "f1": report.f1,
            "grounding_rate": report.grounding_rate,
            "hallucination_rate": report.hallucination_rate,
        },
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run DocVerify baseline evaluation.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--split", choices=["dev", "test", "public_samples"], default="dev")
    parser.add_argument("--provider", choices=["groq", "openai", "mock"], default="mock")
    parser.add_argument("--model", type=str, default=None)
    parser.add_argument("--run-name", type=str, default=None)
    args = parser.parse_args()

    report = run_baseline_eval(
        data_dir=args.data_dir,
        split=args.split,
        provider=args.provider,
        model=args.model,
        run_name=args.run_name,
    )
    print(format_report_markdown(report))


if __name__ == "__main__":
    main()
