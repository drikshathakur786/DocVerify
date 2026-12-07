"""Deterministic offline mock extractor used when no LLM API key is configured."""

from __future__ import annotations

import json
import re
from typing import Any

from docverify.core.schemas import DocumentRecord
from docverify.eval.runner import _naive_mock_extractor_response


def mock_pipeline_extractor(
    _doc: DocumentRecord,
    context_text: str,
    field_names: list[str],
    *,
    strict_model: bool = True,
) -> str:
    """Deterministic mock extractor for offline demos, tests, and pipeline ablations."""
    is_repair = "REPAIR INSTRUCTIONS" in context_text
    raw = json.loads(_naive_mock_extractor_response("", context_text))
    fields: dict[str, dict[str, Any]] = raw.get("fields", {})

    if not is_repair and not strict_model and "monthly_rent_inr" in fields and "superseded" in context_text:
        fields["monthly_rent_inr"]["evidence_quote"] = "Estimated rent figure"

    if is_repair or strict_model:
        if "property_address" in field_names:
            addr_m = re.search(r"(?:premises at|Premises:|Address:)\s*([^\n|]+)", context_text)
            if addr_m:
                quote = addr_m.group(0).strip().rstrip("|").strip()
                val = addr_m.group(1).strip().rstrip(".|").strip()
                fields["property_address"] = {
                    "status": "found",
                    "value": val,
                    "evidence_quote": quote,
                    "confidence": 0.9,
                }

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

        if "monthly_rent_inr" in field_names:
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
