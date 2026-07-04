"""Primary RetrievalTraceStore: persists RetrievalTrace in PostgreSQL.

Implements application.ports.RetrievalTraceStore (ADR-017 step 2).
Write-once, same discipline as telemetry_repository.py.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.application.ports import RetrievalTrace, RetrievedChunk

from .models import RetrievalTraceModel


def _chunk_to_dict(chunk: RetrievedChunk) -> dict:
    return {
        "document_id": chunk.document_id,
        "page": chunk.page,
        "chunk_id": chunk.chunk_id,
        "text": chunk.text,
        "score": chunk.score,
    }


def _chunk_from_dict(data: dict) -> RetrievedChunk:
    return RetrievedChunk(
        document_id=data["document_id"],
        page=data["page"],
        chunk_id=data["chunk_id"],
        text=data["text"],
        score=data["score"],
    )


class SqlAlchemyRetrievalTraceStore:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, trace: RetrievalTrace) -> None:
        self._session.add(
            RetrievalTraceModel(
                trace_id=trace.trace_id,
                question=trace.question,
                retrieval_strategy_version=trace.retrieval_strategy_version,
                candidates=[_chunk_to_dict(c) for c in trace.candidates],
                selected=[_chunk_to_dict(c) for c in trace.selected],
                created_at=trace.created_at,
            )
        )
        self._session.commit()

    def get(self, trace_id: str) -> RetrievalTrace | None:
        model = self._session.get(RetrievalTraceModel, trace_id)
        if model is None:
            return None
        return RetrievalTrace(
            trace_id=model.trace_id,
            question=model.question,
            retrieval_strategy_version=model.retrieval_strategy_version,
            candidates=tuple(_chunk_from_dict(c) for c in model.candidates),
            selected=tuple(_chunk_from_dict(c) for c in model.selected),
            created_at=model.created_at,
        )
