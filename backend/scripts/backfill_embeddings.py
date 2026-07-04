"""Backfill embeddings for chunks stored before the semantic retriever (ADR-017).

Chunks ingested by the lexical-era pipeline (or with the embedder off) have a
NULL ``embedding`` column. This walks those, embeds their text with the
configured local model, and writes the vectors back — after which the
EmbeddingRetriever reads them at query time instead of embedding on the fly.

Idempotent: only touches chunks whose embedding IS NULL. Safe to re-run.

Run from backend/ with the live DB up (docker decisionai-verify on :5544),
using the venv python:
    python -m scripts.backfill_embeddings
"""

from __future__ import annotations

import sys
from pathlib import Path

# Make `app` importable when launched as a loose script (see ingest_corpus.py).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.infrastructure.db.document_store import SqlAlchemyDocumentStore
from app.infrastructure.db.session import SessionLocal
from app.infrastructure.embedding.fastembed_embedder import FastEmbedEmbedder


def main() -> int:
    session = SessionLocal()
    try:
        store = SqlAlchemyDocumentStore(session)
        pending = store.chunks_missing_embeddings()
        if not pending:
            print("No chunks missing embeddings — nothing to backfill.")
            return 0

        print(f"Embedding {len(pending)} chunk(s) with {settings.embedding_model} ...")
        embedder = FastEmbedEmbedder(model_name=settings.embedding_model)
        vectors = embedder.embed_documents([c.text for c in pending])
        for chunk, vec in zip(pending, vectors):
            store.set_embedding(chunk.chunk_id, vec)
        print(f"Backfilled {len(pending)} chunk(s).")
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    sys.exit(main())
