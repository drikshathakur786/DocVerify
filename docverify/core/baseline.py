"""Single-call LLM baseline extractor (no retrieval, no verifier, no repair loop)."""

from __future__ import annotations

import json
import re
from typing import Any

from docverify.core.domain import DomainSpec
from docverify.core.llm import LLMClient
from docverify.core.logging import get_logger, set_request_id
from docverify.core.schemas import DocumentRecord, ExtractionResult, FieldResult

logger = get_logger(__name__)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


def _strip_json_fences(raw: str) -> str:
    cleaned = _CODE_FENCE_RE.sub("", raw.strip()).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


class BaselineExtractor:
    """Naive single-LLM-call extractor used as the baseline benchmark."""

    def __init__(
        self,
        llm_client: LLMClient,
        domain: DomainSpec,
        max_doc_chars: int = 24_000,
    ) -> None:
        self.llm_client = llm_client
        self.domain = domain
        self.max_doc_chars = max_doc_chars

    def extract(self, document: DocumentRecord, request_id: str | None = None) -> ExtractionResult:
        """Extract all domain fields in a single LLM call without verification."""
        rid = set_request_id(request_id)
        doc_text = document.text[: self.max_doc_chars]
        if len(document.text) > self.max_doc_chars:
            logger.warning(
                "Document truncated for baseline context budget",
                extra={
                    "event": "baseline_truncation",
                    "doc_id": document.doc_id,
                    "original_chars": len(document.text),
                    "kept_chars": self.max_doc_chars,
                },
            )

        system_prompt, user_prompt = self.domain.build_extraction_prompt(doc_text)
        llm_resp = self.llm_client.complete(system_prompt, user_prompt, json_mode=True)
        fields = self._parse_response(llm_resp.content, document)

        return ExtractionResult(
            doc_id=document.doc_id,
            domain=self.domain.name,
            request_id=rid,
            fields=fields,
            metrics=llm_resp.metrics,
            raw_response=llm_resp.content,
        )

    def _parse_response(
        self,
        raw_content: str,
        document: DocumentRecord,
    ) -> dict[str, FieldResult[Any]]:
        parsed_fields: dict[str, FieldResult[Any]] = {
            name: FieldResult.not_found() for name in self.domain.field_names
        }
        try:
            payload = json.loads(_strip_json_fences(raw_content))
        except json.JSONDecodeError as exc:
            logger.warning(
                "Failed to parse baseline JSON output",
                extra={"event": "baseline_json_error", "doc_id": document.doc_id, "error": str(exc)},
            )
            return parsed_fields

        raw_fields = payload.get("fields", payload) if isinstance(payload, dict) else {}
        if not isinstance(raw_fields, dict):
            return parsed_fields

        for name in self.domain.field_names:
            entry = raw_fields.get(name)
            if not isinstance(entry, dict):
                continue

            status = entry.get("status", "not_found")
            raw_value = entry.get("value")
            if status != "found" or raw_value is None:
                parsed_fields[name] = FieldResult.not_found()
                continue

            normalized_val = self.domain.normalize_value(name, raw_value)
            quote = entry.get("evidence_quote")
            quote_str = str(quote).strip() if quote else None
            char_span: tuple[int, int] | None = None
            page: int | None = None
            if quote_str:
                idx = document.text.find(quote_str)
                if idx != -1:
                    char_span = (idx, idx + len(quote_str))
                    page = document.page_for_offset(idx)

            conf_raw = entry.get("confidence", 0.5)
            try:
                conf = min(1.0, max(0.0, float(conf_raw)))
            except (TypeError, ValueError):
                conf = 0.5

            parsed_fields[name] = FieldResult(
                status="found",
                value=normalized_val,
                evidence_quote=quote_str,
                page=page,
                char_span=char_span,
                confidence=conf,
            )

        return parsed_fields
