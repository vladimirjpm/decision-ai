"""Bulk-ingest a directory of PDFs into the live corpus with embeddings (ADR-017).

Idempotent: a PDF is skipped when a document derived from its filename is already
present (existing ids embed the filename stem, e.g. `ijerph-19-16010-<hex>`), so
re-running never duplicates. New docs are embedded at ingest; any pre-existing
chunks left without a vector are backfilled at the end. Deterministic document
ids (slug of the filename stem, no random suffix) — this is a corpus load, not a
user upload, so stable ids are preferable.

Run from backend/ with the live DB up (docker decisionai-verify on :5544) after
`alembic upgrade head`, using the venv python:
    python -m scripts.ingest_corpus ../data-sources-pdf/COVID
(or `python scripts/ingest_corpus.py <dir>` — the sys.path bootstrap below makes
both work regardless of how it is launched).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# Make `app` importable when launched as a loose script (python scripts/x.py puts
# scripts/ on sys.path, not backend/). Harmless when run with `python -m`.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.infrastructure.db.document_store import SqlAlchemyDocumentStore
from app.infrastructure.db.session import SessionLocal
from app.infrastructure.embedding.fastembed_embedder import FastEmbedEmbedder
from app.infrastructure.ingestion.service import ingest_pdf

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slug(stem: str) -> str:
    return _SLUG_RE.sub("-", stem.lower()).strip("-") or "document"


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python scripts/ingest_corpus.py <pdf-dir>")
        return 2
    pdf_dir = Path(sys.argv[1])
    if not pdf_dir.is_dir():
        print(f"not a directory: {pdf_dir}")
        return 2

    session = SessionLocal()
    try:
        store = SqlAlchemyDocumentStore(session)
        existing_ids = [d.document_id for d in store.list_documents()]
        embedder = FastEmbedEmbedder(model_name=settings.embedding_model)

        ingested, skipped = 0, 0
        for pdf in sorted(pdf_dir.glob("*.pdf")):
            slug = _slug(pdf.stem)
            already = any(i == slug or i.startswith(slug + "-") for i in existing_ids)
            if already:
                skipped += 1
                continue
            chunks = ingest_pdf(pdf, slug, pdf.name, store, embedder=embedder)
            print(f"  ingested {pdf.name} -> {slug} ({len(chunks)} chunks, embedded)")
            ingested += 1

        print(f"ingest: {ingested} new document(s), {skipped} already present.")

        pending = store.chunks_missing_embeddings()
        if pending:
            print(f"backfilling {len(pending)} pre-existing chunk(s) without vectors ...")
            vectors = embedder.embed_documents([c.text for c in pending])
            for chunk, vec in zip(pending, vectors):
                store.set_embedding(chunk.chunk_id, vec)
            print(f"backfilled {len(pending)} chunk(s).")
        else:
            print("no chunks missing embeddings.")
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    sys.exit(main())
