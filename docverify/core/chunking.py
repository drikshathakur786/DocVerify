"""Clause-aware document chunking with recursive-splitter fallback and exact offsets."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from docverify.core.schemas import DocumentRecord

_CLAUSE_BOUNDARY_RE = re.compile(
    r"^(?:"
    r"\d+(?:\.\d+)*[.)]\s+"
    r"|\(\d+\)\s+"
    r"|(?:ARTICLE|CLAUSE|SECTION)\s+\d+"
    r"|[A-Z][A-Z\s/&,-]{4,}:\s*"
    r")"
)


class Chunk(BaseModel):
    """A retrievable text span with document, page, and character provenance."""

    chunk_id: str
    doc_id: str
    page: int = Field(ge=1)
    char_start: int = Field(ge=0)
    char_end: int = Field(gt=0)
    heading: str | None = None
    text: str


def _line_spans(text: str) -> list[tuple[int, int, str]]:
    """Return `(start, end, line_without_newline)` for every line in `text`."""
    spans: list[tuple[int, int, str]] = []
    pos = 0
    for raw_line in text.splitlines(keepends=True):
        stripped = raw_line.rstrip("\r\n")
        spans.append((pos, pos + len(stripped), stripped))
        pos += len(raw_line)
    return spans


def _is_heading_or_clause_start(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    if _CLAUSE_BOUNDARY_RE.match(s):
        return True
    return bool(len(s) <= 72 and s.isupper() and any(ch.isalpha() for ch in s))


def _split_large_span(
    full_text: str,
    start: int,
    end: int,
    max_chars: int,
    overlap: int,
) -> list[tuple[int, int]]:
    """Recursively split `[start, end)` on paragraphs, newlines, sentences, or words."""
    if end - start <= max_chars:
        return [(start, end)]

    separators = ("\n\n", "\n", ". ", " ")
    sub = full_text[start:end]
    best_split: int | None = None

    for sep in separators:
        search_limit = min(len(sub), max_chars)
        pos = sub.rfind(sep, max_chars // 3, search_limit)
        if pos != -1:
            best_split = start + pos + len(sep)
            break

    if best_split is None or best_split <= start:
        best_split = start + max_chars

    next_start = max(start + 1, best_split - overlap)
    if next_start >= end:
        return [(start, end)]

    return [(start, best_split), *_split_large_span(full_text, next_start, end, max_chars, overlap)]


def chunk_document(
    document: DocumentRecord,
    *,
    max_chunk_chars: int = 900,
    min_chunk_chars: int = 120,
    overlap_chars: int = 100,
) -> list[Chunk]:
    """Split a `DocumentRecord` into clause-aware chunks with recursive fallback."""
    text = document.text
    if not text.strip():
        return []

    lines = _line_spans(text)
    raw_blocks: list[tuple[int, int, str | None]] = []

    block_start: int | None = None
    block_end = 0
    current_heading: str | None = None

    for l_start, l_end, content in lines:
        if not content.strip():
            continue
        if _is_heading_or_clause_start(content) and block_start is not None:
            # Flush previous block unless it is only a short title header with no body yet.
            prev_text = text[block_start:block_end].strip()
            if len(prev_text) >= min_chunk_chars or "\n" in prev_text:
                raw_blocks.append((block_start, block_end, current_heading))
                block_start = l_start
                block_end = l_end
                current_heading = content.strip()[:80]
                continue

        if block_start is None:
            block_start = l_start
            current_heading = content.strip()[:80] if _is_heading_or_clause_start(content) else None
        block_end = l_end

    if block_start is not None and block_end > block_start:
        raw_blocks.append((block_start, block_end, current_heading))

    # Fallback if no clause boundaries created multiple blocks and text is long.
    if not raw_blocks:
        raw_blocks = [(0, len(text), None)]

    chunks: list[Chunk] = []
    idx = 0
    for b_start, b_end, heading in raw_blocks:
        for s_start, s_end in _split_large_span(text, b_start, b_end, max_chunk_chars, overlap_chars):
            span_text = text[s_start:s_end].strip()
            if not span_text:
                continue
            # Adjust offsets to exact stripped substring inside `text`.
            actual_start = text.find(span_text, s_start, s_end)
            if actual_start == -1:
                actual_start = s_start
                actual_end = s_end
            else:
                actual_end = actual_start + len(span_text)

            chunks.append(
                Chunk(
                    chunk_id=f"{document.doc_id}_c{idx:04d}",
                    doc_id=document.doc_id,
                    page=document.page_for_offset(actual_start),
                    char_start=actual_start,
                    char_end=actual_end,
                    heading=heading,
                    text=span_text,
                )
            )
            idx += 1

    return chunks
