"""Domain-agnostic contract and registry for plugging in new document domains."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel

from docverify.core.schemas import FieldResult


class DomainSpec(ABC):
    """Contract every extraction domain must implement (schema + prompts + validators)."""

    name: str
    schema_cls: type[BaseModel]

    @property
    def field_names(self) -> list[str]:
        """Return the ordered list of extractable field names from `schema_cls`."""
        return list(self.schema_cls.model_fields.keys())

    @abstractmethod
    def build_extraction_prompt(
        self,
        document_text: str,
        field_names: list[str] | None = None,
    ) -> tuple[str, str]:
        """Build `(system_prompt, user_prompt)` for extracting fields from text."""

    @abstractmethod
    def normalize_value(self, field_name: str, value: Any) -> Any:
        """Normalize a raw extracted value into canonical typed form for comparison."""

    @abstractmethod
    def validate_extraction(self, fields: dict[str, FieldResult[Any]]) -> dict[str, list[str]]:
        """Run domain-specific consistency and rule checks on extracted fields.

        Returns a mapping of `field_name -> list[error_message]` for failing fields.
        """


class DomainRegistry:
    """Simple registry mapping domain names to `DomainSpec` instances."""

    def __init__(self) -> None:
        self._domains: dict[str, DomainSpec] = {}

    def register(self, spec: DomainSpec) -> None:
        """Register a domain spec by its `name`."""
        self._domains[spec.name] = spec

    def get(self, name: str) -> DomainSpec:
        """Fetch a registered domain spec or raise KeyError with helpful context."""
        if name not in self._domains:
            available = ", ".join(sorted(self._domains)) or "<none>"
            raise KeyError(f"Unknown domain {name!r}. Registered domains: {available}")
        return self._domains[name]

    def list_domains(self) -> list[str]:
        """Return sorted names of all registered domains."""
        return sorted(self._domains.keys())


domain_registry = DomainRegistry()
