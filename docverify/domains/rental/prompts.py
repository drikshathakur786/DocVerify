"""Prompt templates for Indian residential rental agreement extraction."""

from __future__ import annotations

from docverify.domains.rental.schema import RENTAL_FIELD_DESCRIPTIONS

SYSTEM_PROMPT = """You are a precise legal document information extraction engine.
Your job is to extract structured terms from Indian residential rental / leave-and-license agreements.

CRITICAL RULES:
1. Only extract values explicitly supported by the provided document text. Never guess or infer missing numbers.
2. For every field with status="found", provide an exact verbatim `evidence_quote` copied from the document text.
3. If a field is absent, unspecified, or cannot be determined without guessing, set:
   {"status": "not_found", "value": null, "evidence_quote": null, "confidence": 0.0}
4. Ignore distractor numbers such as previous rent, brokerage fees, stamp duty, or separate parking charges unless explicitly part of the requested field.
5. Return ONLY valid JSON matching the requested schema."""


def build_rental_extraction_prompt(
    document_text: str,
    field_names: list[str] | None = None,
) -> tuple[str, str]:
    """Return `(system_prompt, user_prompt)` for extracting rental terms."""
    selected = field_names or list(RENTAL_FIELD_DESCRIPTIONS.keys())
    field_spec_lines = [
        f'- "{name}": {RENTAL_FIELD_DESCRIPTIONS[name]}'
        for name in selected
        if name in RENTAL_FIELD_DESCRIPTIONS
    ]
    fields_block = "\n".join(field_spec_lines)

    user_prompt = f"""Extract the following fields from the rental agreement below.

FIELDS TO EXTRACT:
{fields_block}

OUTPUT JSON FORMAT:
{{
  "fields": {{
    "<field_name>": {{
      "status": "found" | "not_found",
      "value": <typed_value_or_null>,
      "evidence_quote": "<exact verbatim quote from document or null>",
      "confidence": <float between 0.0 and 1.0>
    }}
  }}
}}

DOCUMENT TEXT:
<<<
{document_text}
>>>"""
    return SYSTEM_PROMPT, user_prompt
