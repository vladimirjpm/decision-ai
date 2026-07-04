"""Ports: the seams between the application core and the outside world.

These are the contracts the infrastructure layer implements. The most
important one is ReasoningEngine: in Phase 1 a scripted implementation sits
behind it, and swapping in a real LLM means providing another implementation
of this exact interface — nothing in the domain or application changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, Sequence

from app.domain.decision_spec import DecisionSpec
from app.domain.investigation import (
    Conclusion,
    EvidenceRef,
    Hypothesis,
    Investigation,
    InvestigationQuestion,
)

from .telemetry import CostEstimate, InvestigationTelemetry, UsageReport


@dataclass(frozen=True)
class RetrievedChunk:
    """One candidate chunk handed to the reasoner (ADR-017 reasoning contract).

    Retrieval-layer data, not a domain concept: the domain only ever sees the
    EvidenceRef the reasoner derives from a chunk it accepted or rejected.
    Chunks filtered out before reaching the reasoner (below top-K, below score
    threshold) never become a RetrievedChunk here — they live only in the
    retrieval trace store (ADR-017 step 2), not in this contract.
    """

    document_id: str
    page: int
    chunk_id: str
    text: str
    score: float


@dataclass(frozen=True)
class ReasoningResult:
    """What the reasoning engine returns for a given question + evidence set."""

    hypotheses: tuple[Hypothesis, ...]
    evidence: tuple[EvidenceRef, ...]
    conclusion: Conclusion
    # Provider-neutral operational usage (ADR-010). The scripted engine reports
    # an empty report; a real LLM/RAG engine fills it with token/call counts.
    usage: UsageReport = UsageReport()
    # ADR-021: search queries the engine wants executed before it can ground a
    # conclusion (multi-hop). Only honoured when the orchestrator offered a
    # follow-up round (allow_followup=True); the conclusion in this result is
    # then the engine's best effort from current evidence, used as-is only if
    # the follow-up budget is exhausted.
    followup_queries: tuple[str, ...] = ()


class ReasoningEngine(Protocol):
    # Version of the engine that produced a run, recorded in the ExecutionRecord
    # so a result's operational footprint is attributable (ADR-010).
    version: str

    def reason(
        self,
        question: InvestigationQuestion,
        retrieved_chunks: tuple[RetrievedChunk, ...] = (),
        forced_include: frozenset[str] = frozenset(),
        forced_exclude: frozenset[str] = frozenset(),
        allow_followup: bool = False,
        executed_followups: tuple[str, ...] = (),
    ) -> ReasoningResult:
        """Evaluate evidence and produce a conclusion.

        retrieved_chunks are the retrieval candidates (ADR-017); the scripted
        engine ignores them and keeps using its hardcoded catalog. A real
        engine must accept/reject each chunk it evaluates, filling
        EvidenceRef.document_id/page/chunk_id/hypothesis_id from it, and
        report a reason for every decision.

        forced_include / forced_exclude carry the source ids the user insists on
        bringing into play or removing (the challenge mechanic). The engine must
        honour them and report how they change the conclusion and confidence.

        allow_followup / executed_followups drive the ADR-021 follow-up round:
        allow_followup=True offers the engine one round of follow-up retrieval
        (it may fill ReasoningResult.followup_queries instead of concluding
        from absence); a non-empty executed_followups says those queries were
        already run, the extra chunks are included, and the engine must
        conclude now. Engines without the capability ignore both.
        """
        ...


class CostCalculator(Protocol):
    """Turns provider-neutral usage into an estimated cost (ADR-010 #9).

    Lives behind a port so the domain never sees vendor pricing; the pricing
    table is an infrastructure concern.
    """

    def estimate(self, usage: UsageReport) -> CostEstimate: ...


class InvestigationRepository(Protocol):
    def add(self, investigation: Investigation) -> None: ...

    def get(self, investigation_id: str) -> Investigation:
        """Return the aggregate or raise InvestigationNotFound."""
        ...

    def list_tree(self, root_id: str) -> list[Investigation]:
        """Return the root and all its branch descendants (via parent_id).

        Raises InvestigationNotFound if the root does not exist.
        """
        ...


class DecisionNormalizer(Protocol):
    """Proposes a structured DecisionSpec from free-text user input (ADR-014).

    The scripted implementation returns a fixed spec for the demo. The LLM
    implementation classifies into DecisionType and extracts grounded fields.
    Swapping implementations never touches the domain or use-cases.
    """

    version: str

    def normalize(self, question: str) -> DecisionSpec:
        """Return a proposed DecisionSpec for the given free-text question."""
        ...


class TelemetryStore(Protocol):
    """Persistence for the ExecutionRecord summary (ADR-010).

    Separate from InvestigationRepository: telemetry is owned by an investigation
    by id but is not part of the aggregate. Write-once; ``get`` re-derives the
    aggregate-derivable fields from the supplied Investigation.
    """

    def add(self, telemetry: InvestigationTelemetry) -> None: ...

    def get(self, investigation: Investigation) -> InvestigationTelemetry | None:
        """Return the recorded telemetry for a run, or None if none was stored."""
        ...


@dataclass(frozen=True)
class IngestedChunk:
    """One chunk produced by ingestion (ADR-017 step 1).

    document_id + page + chunk boundary + text, plus an optional precomputed
    ``embedding`` — the Phase-5 extension this shape was designed to grow into
    (ADR-017). ``embedding`` is None for lexical-only corpora and for chunks
    stored before migration 0009; the EmbeddingRetriever falls back to
    embedding the text on the fly when it is absent, so the field is purely a
    cache of ingestion-time work, never a required input. A RetrievedChunk
    (used by the reasoner) is this same reference plus a retrieval score,
    produced by the retrieval step (ADR-017 step 2), not by ingestion.
    """

    document_id: str
    chunk_id: str
    page: int
    position: int
    text: str
    # L2-normalized embedding vector, or None when the corpus was ingested
    # without an embedder. tuple (not list) so IngestedChunk stays hashable/frozen.
    embedding: tuple[float, ...] | None = None


@dataclass(frozen=True)
class DocumentSummary:
    """One ingested document, for listing (not for reasoning — the reasoner
    reads chunks, never this summary)."""

    document_id: str
    title: str
    chunk_count: int


class DocumentStore(Protocol):
    """Persistence for ingested documents and their chunks (ADR-017 step 1).

    Infrastructure concern, not the domain: EvidenceRef only ever holds a
    document_id/page/chunk_id reference (ADR-003 boundary), never chunk text.
    The chunk text itself lives here, keyed by chunk_id, for retrieval and
    reasoning to read at query time.
    """

    def add_document(self, document_id: str, title: str) -> None: ...

    def add_chunks(self, chunks: tuple[IngestedChunk, ...]) -> None: ...

    def list_chunks(self, document_id: str) -> tuple[IngestedChunk, ...]:
        """Return all chunks for one document, in page/position order."""
        ...

    def list_all_chunks(self) -> tuple[IngestedChunk, ...]:
        """Return every chunk across every ingested document (ADR-017 step 5:
        multi-document verdict). No ANN index yet — MVP retrieval brute-forces
        this whole set, which is fine at corpus sizes an investigation deals
        with; an index is a Phase 5 extension, not a blocker."""
        ...

    def list_documents(self) -> tuple[DocumentSummary, ...]:
        """Return every ingested document with its chunk count, for the
        upload-confirmation / corpus-overview UI."""
        ...


class Embedder(Protocol):
    """Turns text into a dense semantic vector (ADR-017 retrieval extension).

    A pure infrastructure port, exactly like ReasoningEngine: the default
    implementation is a local ONNX model (FastEmbedEmbedder) so levels 1-2 of
    the eval suite stay offline and deterministic; a hosted embeddings API is a
    later implementation of this same port. Query and document text are embedded
    through separate methods because instruction-tuned models (BGE) prepend a
    retrieval instruction to the *query* only — mixing the two silently degrades
    ranking quality. Vectors are L2-normalized, so cosine similarity is a dot
    product downstream.
    """

    version: str
    dim: int

    def embed_documents(self, texts: Sequence[str]) -> tuple[tuple[float, ...], ...]:
        """Embed corpus chunks (no query instruction prefix)."""
        ...

    def embed_query(self, text: str) -> tuple[float, ...]:
        """Embed one search query (with the model's retrieval instruction)."""
        ...


class Retriever(Protocol):
    """Scores chunks against a question (ADR-017 step 2).

    Ranks every chunk it is given — it does not decide top-K, that is the
    caller's job (application.retrieval.run_retrieval), so the same ranking
    can back both the "selected" and "candidates" halves of a RetrievalTrace.
    A scripted/lexical implementation is the MVP placeholder, exactly as
    ScriptedReasoningEngine stands in for LlmReasoningEngine — real embeddings
    are a later implementation of this same port, not a different phase.
    """

    version: str

    def retrieve(
        self,
        question: str,
        chunks: tuple[IngestedChunk, ...],
    ) -> tuple[RetrievedChunk, ...]:
        """Return every chunk as a RetrievedChunk, ordered by score descending."""
        ...


@dataclass(frozen=True)
class RetrievalTrace:
    """Immutable record of one retrieval run (ADR-017 step 2).

    Same shape as ExecutionRecord (ADR-010): write-once, owned by a run id,
    not part of any domain aggregate. ``candidates`` is every chunk scored;
    ``selected`` is the top-K slice actually handed to the reasoner. Keeping
    both is what lets a later comparison explain *why* a chunk was or was not
    used (ADR-016) — not yet linked to Investigation.id; that linkage lands
    in ADR-017 step 5 (multi-document verdict + full trace).
    """

    trace_id: str
    question: str
    retrieval_strategy_version: str
    candidates: tuple[RetrievedChunk, ...]
    selected: tuple[RetrievedChunk, ...]
    created_at: datetime


class RetrievalTraceStore(Protocol):
    """Persistence for RetrievalTrace. Write-once, keyed by trace_id."""

    def add(self, trace: RetrievalTrace) -> None: ...

    def get(self, trace_id: str) -> RetrievalTrace | None: ...
