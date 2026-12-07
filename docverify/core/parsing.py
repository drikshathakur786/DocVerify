"""Document parsing with PyMuPDF primary, pdfplumber fallback, and idempotent doc IDs."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import BinaryIO

from docverify.core.logging import get_logger
from docverify.core.schemas import DocumentRecord

logger = get_logger(__name__)


class DocumentParseError(RuntimeError):
    """Raised when a document cannot be parsed or contains no extractable text."""


def compute_doc_id(content: bytes | str) -> str:
    """Compute a deterministic content-addressed document ID for idempotent ingestion."""
    raw = content.encode("utf-8") if isinstance(content, str) else content
    digest = hashlib.sha256(raw).hexdigest()[:16]
    return f"doc_{digest}"


def _assemble_pages(page_texts: list[str]) -> tuple[str, list[tuple[int, int]]]:
    """Join page strings with double newlines and track exact 0-based page char offsets."""
    full_parts: list[str] = []
    offsets: list[tuple[int, int]] = []
    cursor = 0
    for idx, page_text in enumerate(page_texts):
        cleaned = page_text.rstrip()
        if idx > 0:
            full_parts.append("\n\n")
            cursor += 2
        start = cursor
        full_parts.append(cleaned)
        cursor += len(cleaned)
        offsets.append((start, max(start + 1, cursor)))
    return "".join(full_parts), offsets


def _extract_with_pymupdf(pdf_bytes: bytes) -> list[str]:
    import fitz

    pages: list[str] = []
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for page in doc:
            pages.append(page.get_text("text") or "")
    return pages


def _extract_with_pdfplumber(pdf_bytes: bytes) -> list[str]:
    import io

    import pdfplumber

    pages: list[str] = []
    stream: BinaryIO = io.BytesIO(pdf_bytes)
    with pdfplumber.open(stream) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
    return pages


def parse_pdf_bytes(
    pdf_bytes: bytes,
    *,
    domain: str = "rental",
    doc_id: str | None = None,
    filename: str | None = None,
) -> DocumentRecord:
    """Extract page-aligned text from PDF bytes using PyMuPDF with pdfplumber fallback."""
    if not pdf_bytes:
        raise DocumentParseError("Empty PDF payload provided.")

    resolved_id = doc_id or compute_doc_id(pdf_bytes)
    parser_used = "pymupdf"
    pages: list[str] = []

    try:
        pages = _extract_with_pymupdf(pdf_bytes)
    except Exception as exc:
        logger.warning(
            "PyMuPDF failed; falling back to pdfplumber",
            extra={"event": "parse_fallback", "doc_id": resolved_id, "error": str(exc)},
        )
        pages = []

    if not any(p.strip() for p in pages):
        parser_used = "pdfplumber"
        try:
            pages = _extract_with_pdfplumber(pdf_bytes)
        except Exception as exc:
            raise DocumentParseError(
                f"Failed to parse PDF {filename or resolved_id} with both PyMuPDF and pdfplumber: {exc}"
            ) from exc

    if not any(p.strip() for p in pages):
        raise DocumentParseError(
            f"PDF {filename or resolved_id} contains no extractable text (scanned PDF without OCR)."
        )

    text, page_offsets = _assemble_pages(pages)
    logger.info(
        "Parsed PDF document",
        extra={
            "event": "document_parsed",
            "doc_id": resolved_id,
            "parser": parser_used,
            "pages": len(pages),
            "chars": len(text),
        },
    )
    return DocumentRecord(
        doc_id=resolved_id,
        domain=domain,
        text=text,
        page_offsets=page_offsets,
        metadata={"source_type": "pdf", "parser": parser_used, "filename": filename},
    )


def parse_text(
    text: str,
    *,
    domain: str = "rental",
    doc_id: str | None = None,
    filename: str | None = None,
) -> DocumentRecord:
    """Wrap raw text into a `DocumentRecord`, preserving page breaks (`\\f`) if present."""
    if not text or not text.strip():
        raise DocumentParseError("Empty text document provided.")

    resolved_id = doc_id or compute_doc_id(text)
    if "\f" in text:
        pages = text.split("\f")
        joined, offsets = _assemble_pages(pages)
    else:
        joined = text
        offsets = [(0, len(text))]

    return DocumentRecord(
        doc_id=resolved_id,
        domain=domain,
        text=joined,
        page_offsets=offsets,
        metadata={"source_type": "text", "parser": "text", "filename": filename},
    )


def parse_file(
    path: Path,
    *,
    domain: str = "rental",
    doc_id: str | None = None,
) -> DocumentRecord:
    """Parse a `.pdf` or `.txt` file from disk into a `DocumentRecord`."""
    if not path.exists():
        raise FileNotFoundError(f"Document not found: {path}")

    raw_bytes = path.read_bytes()
    if path.suffix.lower() == ".pdf":
        return parse_pdf_bytes(raw_bytes, domain=domain, doc_id=doc_id, filename=path.name)
    return parse_text(
        raw_bytes.decode("utf-8", errors="replace"),
        domain=domain,
        doc_id=doc_id,
        filename=path.name,
    )
