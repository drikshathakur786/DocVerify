"""Tests for core schemas, settings, logging, and domain registry."""

from __future__ import annotations

import json
import logging

import pytest
from pydantic import ValidationError

from docverify.core.config import Settings
from docverify.core.domain import DomainRegistry
from docverify.core.logging import StructuredJsonFormatter, set_request_id
from docverify.core.schemas import DocumentRecord, FieldResult
from docverify.domains.rental.validators import RentalDomainSpec


def test_field_result_invariants() -> None:
    nf = FieldResult.not_found("missing clause")
    assert nf.status == "not_found"
    assert nf.value is None
    assert nf.confidence == 0.0
    assert nf.notes == ["missing clause"]

    # Setting status='not_found' clears any accidental values.
    cleared = FieldResult(status="not_found", value=123, evidence_quote="abc", confidence=0.9)
    assert cleared.value is None
    assert cleared.evidence_quote is None
    assert cleared.confidence == 0.0

    with pytest.raises(ValidationError):
        FieldResult(status="found", value=None)

    with pytest.raises(ValidationError):
        FieldResult(status="found", value="ok", char_span=(10, 5))


def test_document_page_for_offset() -> None:
    doc = DocumentRecord(
        doc_id="d1",
        domain="rental",
        text="page1 text\npage2 text",
        page_offsets=[(0, 11), (11, 21)],
    )
    assert doc.page_for_offset(0) == 1
    assert doc.page_for_offset(11) == 2
    assert doc.page_for_offset(999) == 2


def test_settings_and_secret_masking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCVERIFY_LLM_PROVIDER", "openai")
    monkeypatch.setenv("GROQ_API_KEY", "super-secret-value")
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "openai"
    assert "super-secret-value" not in repr(settings)


def test_structured_logging_includes_request_id() -> None:
    rid = set_request_id("req-abc123")
    assert rid == "req-abc123"
    formatter = StructuredJsonFormatter()
    record = logging.LogRecord(
        name="docverify.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="hello",
        args=(),
        exc_info=None,
    )
    record.custom_metric = 42
    parsed = json.loads(formatter.format(record))
    assert parsed["request_id"] == "req-abc123"
    assert parsed["custom_metric"] == 42


def test_domain_registry() -> None:
    reg = DomainRegistry()
    spec = RentalDomainSpec()
    reg.register(spec)
    assert reg.list_domains() == ["rental"]
    assert reg.get("rental") is spec
    with pytest.raises(KeyError):
        reg.get("invoices")
