"""Splits page text into chunks (ADR-017 step 1).

Minimal strategy: paragraph-based, greedily packed up to max_chars. No
overlap, no full semantic splitting — those are retrieval-quality knobs that
belong to Phase 5 extensions, not the first working slice. chunk_id is
deterministic (document_id:page:position) so re-ingesting the same document
with the same chunker produces stable ids.

One safety net that IS in scope: a "\\n\\n"-delimited paragraph relies on the
PDF actually having blank lines between paragraphs. Multi-column academic
PDFs often don't — pdf_reader's layout-mode extraction reduces but doesn't
eliminate this, so a whole page can arrive as one un-broken block longer than
max_chars. Without a fallback that block becomes one oversized, low-precision
chunk. _split_oversized breaks it on sentence boundaries instead, so a single
chunk still corresponds to a bounded, readable span — never a full page.
"""

from __future__ import annotations

import re

from app.application.ports import IngestedChunk

DEFAULT_MAX_CHARS = 1000

_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")


def _split_oversized(text: str, max_chars: int) -> list[str]:
    """Break one too-long unit into <=max_chars pieces on sentence boundaries.
    Falls back to a hard slice only if a single "sentence" itself is still
    too long (e.g. punctuation-free, garbled column text) — better than
    silently emitting a page-sized chunk."""
    if len(text) <= max_chars:
        return [text]
    sentences = [s for s in _SENTENCE_BOUNDARY.split(text) if s]
    pieces: list[str] = []
    buffer = ""
    for sentence in sentences:
        candidate = f"{buffer} {sentence}" if buffer else sentence
        if buffer and len(candidate) > max_chars:
            pieces.append(buffer)
            buffer = sentence
        else:
            buffer = candidate
    if buffer:
        pieces.append(buffer)
    return [
        piece[i : i + max_chars]
        for piece in pieces
        for i in range(0, len(piece), max_chars)
    ]


def chunk_pages(
    document_id: str,
    pages: list[str],
    max_chars: int = DEFAULT_MAX_CHARS,
) -> tuple[IngestedChunk, ...]:
    """Chunk every page of a document. Pages are 0-indexed in; page numbers
    reported on chunks are 1-indexed (how a user refers to a PDF page)."""
    chunks: list[IngestedChunk] = []
    for page_index, page_text in enumerate(pages):
        page_number = page_index + 1
        raw_paragraphs = [p.strip() for p in page_text.split("\n\n") if p.strip()]
        paragraphs = [
            piece
            for raw in raw_paragraphs
            for piece in _split_oversized(raw, max_chars)
        ]
        if not paragraphs:
            continue
        position = 0
        buffer = ""
        for paragraph in paragraphs:
            candidate = f"{buffer}\n\n{paragraph}" if buffer else paragraph
            if buffer and len(candidate) > max_chars:
                position += 1
                chunks.append(
                    IngestedChunk(
                        document_id=document_id,
                        chunk_id=f"{document_id}:p{page_number}:c{position}",
                        page=page_number,
                        position=position,
                        text=buffer,
                    )
                )
                buffer = paragraph
            else:
                buffer = candidate
        if buffer:
            position += 1
            chunks.append(
                IngestedChunk(
                    document_id=document_id,
                    chunk_id=f"{document_id}:p{page_number}:c{position}",
                    page=page_number,
                    position=position,
                    text=buffer,
                )
            )
    return tuple(chunks)
