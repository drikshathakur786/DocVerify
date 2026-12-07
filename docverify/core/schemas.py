"""Core domain-agnostic Pydantic v2 schemas for document extraction and provenance."""

from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field, model_validator

T = TypeVar("T")

FieldStatus = Literal["found", "not_found", "needs_review"]


class FieldResult(BaseModel, Generic[T]):
    """Extracted value paired with verbatim source evidence and provenance."""

    status: FieldStatus = "not_found"
    value: T | None = None
    evidence_quote: str | None = None
    page: int | None = Field(default=None, ge=1)
    char_span: tuple[int, int] | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _enforce_status_invariants(self) -> FieldResult[T]:
        if self.char_span is not None:
            start, end = self.char_span
            if start < 0 or end <= start:
                raise ValueError(f"Invalid char_span {self.char_span}: must satisfy 0 <= start < end")

        if self.status == "not_found":
            self.value = None
            self.evidence_quote = None
            self.page = None
            self.char_span = None
            self.confidence = 0.0
        elif self.status == "found" and self.value is None:
            raise ValueError("FieldResult with status='found' must have a non-null value")

        return self

    @classmethod
    def not_found(cls, note: str | None = None) -> FieldResult[T]:
        """Construct an explicit abstention result."""
        notes = [note] if note else []
        return cls(status="not_found", notes=notes)


class LLMCallMetrics(BaseModel):
    """Operational telemetry for one or more LLM calls in a run."""

    provider: str
    model: str
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    latency_ms: float = Field(default=0.0, ge=0.0)
    cost_usd: float = Field(default=0.0, ge=0.0)
    attempts: int = Field(default=1, ge=1)


class DocumentRecord(BaseModel):
    """In-memory representation of a document with optional page boundary offsets."""

    doc_id: str
    domain: str
    text: str
    page_offsets: list[tuple[int, int]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _default_page_offsets(self) -> DocumentRecord:
        if not self.page_offsets:
            self.page_offsets = [(0, len(self.text))]
        return self

    def page_for_offset(self, char_index: int) -> int:
        """Return the 1-indexed page number containing `char_index`."""
        for page_num, (start, end) in enumerate(self.page_offsets, start=1):
            if start <= char_index < end:
                return page_num
        return len(self.page_offsets)


class ExtractionResult(BaseModel):
    """Complete structured extraction output for a single document."""

    doc_id: str
    domain: str
    request_id: str
    fields: dict[str, FieldResult[Any]]
    metrics: LLMCallMetrics
    raw_response: str | None = None

    @property
    def abstained_fields(self) -> list[str]:
        """Return names of fields marked `not_found`."""
        return [name for name, res in self.fields.items() if res.status == "not_found"]
