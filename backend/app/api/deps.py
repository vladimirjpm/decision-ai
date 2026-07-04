"""FastAPI dependency wiring: one DB session per request, ports resolved here."""

from __future__ import annotations

from typing import Iterator

from functools import lru_cache
from app.application.ports import (
    CostCalculator,
    DecisionNormalizer,
    DocumentStore,
    Embedder,
    ReasoningEngine,
    Retriever,
    RetrievalTraceStore,
)
from app.config import settings
from app.infrastructure.db.document_store import SqlAlchemyDocumentStore
from app.infrastructure.db.repository import SqlAlchemyInvestigationRepository
from app.infrastructure.db.retrieval_trace_repository import (
    SqlAlchemyRetrievalTraceStore,
)
from app.infrastructure.db.session import SessionLocal
from app.infrastructure.db.telemetry_repository import SqlAlchemyTelemetryStore
from app.infrastructure.embedding.fastembed_embedder import FastEmbedEmbedder
from app.infrastructure.pricing import TokenPricingCalculator
from app.infrastructure.reasoning.llm import LlmReasoningEngine
from app.infrastructure.reasoning.scripted import ScriptedReasoningEngine
from app.infrastructure.reasoning.scripted_normalizer import ScriptedDecisionNormalizer
from app.infrastructure.retrieval.embedding_retriever import EmbeddingRetriever
from app.infrastructure.retrieval.lexical_retriever import LexicalRetriever


def get_session() -> Iterator:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def get_reasoning_engine() -> ReasoningEngine:
    if settings.reasoning_engine == "llm":
        return LlmReasoningEngine(
            model=settings.llm_model,
            effort=settings.llm_effort,
            max_tokens=settings.llm_max_tokens,
            timeout_seconds=settings.llm_timeout_seconds,
            api_key=settings.anthropic_api_key,
        )
    return ScriptedReasoningEngine()


def get_repository(session) -> SqlAlchemyInvestigationRepository:
    return SqlAlchemyInvestigationRepository(session)


def get_cost_calculator() -> CostCalculator:
    return TokenPricingCalculator()


def get_telemetry_store(session) -> SqlAlchemyTelemetryStore:
    return SqlAlchemyTelemetryStore(session)


def get_normalizer() -> DecisionNormalizer:
    return ScriptedDecisionNormalizer()


def get_document_store(session) -> DocumentStore:
    return SqlAlchemyDocumentStore(session)


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    """One process-wide embedder — the ONNX model loads once and is reused
    across every request (loading it per request would be prohibitively slow)."""
    return FastEmbedEmbedder(model_name=settings.embedding_model)


def get_retriever() -> Retriever:
    if settings.retriever == "embedding":
        return EmbeddingRetriever(get_embedder())
    return LexicalRetriever()


def get_retrieval_trace_store(session) -> RetrievalTraceStore:
    return SqlAlchemyRetrievalTraceStore(session)
