"""Tests for PDF/text parsing and clause-aware chunking."""

from __future__ import annotations

import fitz
import pytest

from docverify.core.chunking import chunk_document
from docverify.core.parsing import (
    DocumentParseError,
    compute_doc_id,
    parse_pdf_bytes,
    parse_text,
)


def _make_pdf_bytes(pages: list[str]) -> bytes:
    doc = fitz.open()
    for p in pages:
        page = doc.new_page()
        page.insert_text((72, 72), p)
    return doc.tobytes()


def test_parse_pdf_bytes_tracks_pages_and_idempotent_id() -> None:
    pdf_bytes = _make_pdf_bytes(
        [
            "LEAVE AND LICENSE AGREEMENT\n1. RENT: Rs. 30,000/- per month.",
            "2. SECURITY DEPOSIT: Rs. 90,000/- refundable.",
        ]
    )
    doc1 = parse_pdf_bytes(pdf_bytes, filename="lease.pdf")
    doc2 = parse_pdf_bytes(pdf_bytes, filename="lease.pdf")

    assert doc1.doc_id == doc2.doc_id == compute_doc_id(pdf_bytes)
    assert len(doc1.page_offsets) == 2
    idx_p2 = doc1.text.find("SECURITY DEPOSIT")
    assert doc1.page_for_offset(idx_p2) == 2


def test_parse_empty_raises() -> None:
    with pytest.raises(DocumentParseError):
        parse_text("   ")
    with pytest.raises(DocumentParseError):
        parse_pdf_bytes(b"")


def test_chunk_document_preserves_exact_offsets_and_splits_long_clauses() -> None:
    long_clause = "1. RENT: " + " ".join(["Rent must be paid on time."] * 40)
    second_clause = "2. DEPOSIT: Refundable deposit of Rs. 80,000/-."
    doc = parse_text(f"{long_clause}\n\n{second_clause}")

    chunks = chunk_document(doc, max_chunk_chars=300, min_chunk_chars=50, overlap_chars=40)
    assert len(chunks) >= 3
    for chunk in chunks:
        assert doc.text[chunk.char_start : chunk.char_end] == chunk.text
        assert chunk.page == 1
    assert any("DEPOSIT" in c.text for c in chunks)
