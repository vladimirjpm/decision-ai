"""Ties reading + chunking + storage together (ADR-017 step 1).

Entirely infrastructure-to-infrastructure: reading a PDF and storing chunks
involves no domain aggregate, so this is not a use-case (application/) —
it mirrors infrastructure/seed.py, a small idempotent setup routine.
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from app.application.ports import DocumentStore, Embedder, IngestedChunk

from .chunker import chunk_pages
from .pdf_reader import extract_pages


def ingest_text(
    path: str | Path,
    document_id: str,
    title: str,
    store: DocumentStore,
    embedder: Embedder | None = None,
) -> tuple[IngestedChunk, ...]:
    """Read, chunk, and persist one plain-text/markdown document (ADR-019).

    Pages are delimited by a line containing only `---` (so the synthetic
    regression corpus can exercise page-level provenance); a file without
    delimiters is a single page. Chunking and storage are identical to
    ingest_pdf — only the reader differs.
    """
    text = Path(path).read_text(encoding="utf-8")
    pages = [p.strip() for p in re.split(r"^---$", text, flags=re.MULTILINE)]
    return _ingest_pages(pages, document_id, title, store, embedder)


def ingest_pdf(
    path: str | Path,
    document_id: str,
    title: str,
    store: DocumentStore,
    embedder: Embedder | None = None,
) -> tuple[IngestedChunk, ...]:
    """Read, chunk, and persist one PDF. Returns the chunks that were stored.

    When an embedder is supplied, each chunk is embedded here so the vector is
    persisted alongside the text (the EmbeddingRetriever then reads it back
    instead of re-embedding at query time). Without one, chunks store NULL
    embeddings — valid for the lexical retriever and backfilled later.
    """
    return _ingest_pages(extract_pages(path), document_id, title, store, embedder)


def _ingest_pages(
    pages: list[str],
    document_id: str,
    title: str,
    store: DocumentStore,
    embedder: Embedder | None,
) -> tuple[IngestedChunk, ...]:
    chunks = chunk_pages(document_id, pages)
    if embedder is not None and chunks:
        vectors = embedder.embed_documents([c.text for c in chunks])
        chunks = tuple(
            replace(c, embedding=v) for c, v in zip(chunks, vectors)
        )
    store.add_document(document_id, title)
    store.add_chunks(chunks)
    return chunks
