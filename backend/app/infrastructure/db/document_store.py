"""Primary DocumentStore: persists ingested documents/chunks in PostgreSQL.

Implements application.ports.DocumentStore (ADR-017 step 1).
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.application.ports import DocumentSummary, IngestedChunk

from .models import ChunkModel, DocumentModel


class SqlAlchemyDocumentStore:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_document(self, document_id: str, title: str) -> None:
        if self._session.get(DocumentModel, document_id) is not None:
            return
        self._session.add(
            DocumentModel(
                id=document_id, title=title, created_at=datetime.now(timezone.utc)
            )
        )
        self._session.commit()

    def add_chunks(self, chunks: tuple[IngestedChunk, ...]) -> None:
        for chunk in chunks:
            if self._session.get(ChunkModel, chunk.chunk_id) is not None:
                continue
            self._session.add(
                ChunkModel(
                    id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    page=chunk.page,
                    position=chunk.position,
                    text=chunk.text,
                    embedding=list(chunk.embedding)
                    if chunk.embedding is not None
                    else None,
                )
            )
        self._session.commit()

    def list_chunks(self, document_id: str) -> tuple[IngestedChunk, ...]:
        rows = self._session.scalars(
            select(ChunkModel)
            .where(ChunkModel.document_id == document_id)
            .order_by(ChunkModel.page, ChunkModel.position)
        ).all()
        return tuple(_row_to_chunk(row) for row in rows)

    def list_all_chunks(self) -> tuple[IngestedChunk, ...]:
        rows = self._session.scalars(
            select(ChunkModel).order_by(
                ChunkModel.document_id, ChunkModel.page, ChunkModel.position
            )
        ).all()
        return tuple(_row_to_chunk(row) for row in rows)

    def chunks_missing_embeddings(self) -> tuple[IngestedChunk, ...]:
        """Chunks with no stored embedding — the backfill script's work queue.
        Not part of the DocumentStore port: a maintenance concern, not a
        query-time one, so it lives on the concrete store only."""
        rows = self._session.scalars(
            select(ChunkModel)
            .where(ChunkModel.embedding.is_(None))
            .order_by(ChunkModel.document_id, ChunkModel.page, ChunkModel.position)
        ).all()
        return tuple(_row_to_chunk(row) for row in rows)

    def set_embedding(self, chunk_id: str, embedding: tuple[float, ...]) -> None:
        row = self._session.get(ChunkModel, chunk_id)
        if row is not None:
            row.embedding = list(embedding)
            self._session.commit()

    def list_documents(self) -> tuple[DocumentSummary, ...]:
        rows = self._session.execute(
            select(
                DocumentModel.id,
                DocumentModel.title,
                func.count(ChunkModel.id),
            )
            .outerjoin(ChunkModel, ChunkModel.document_id == DocumentModel.id)
            .group_by(DocumentModel.id, DocumentModel.title)
            .order_by(DocumentModel.created_at)
        ).all()
        return tuple(
            DocumentSummary(document_id=doc_id, title=title, chunk_count=count)
            for doc_id, title, count in rows
        )


def _row_to_chunk(row: ChunkModel) -> IngestedChunk:
    return IngestedChunk(
        document_id=row.document_id,
        chunk_id=row.id,
        page=row.page,
        position=row.position,
        text=row.text,
        embedding=tuple(row.embedding) if row.embedding is not None else None,
    )
