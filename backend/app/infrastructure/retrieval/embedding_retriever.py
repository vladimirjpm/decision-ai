"""Semantic Retriever: ranks chunks by embedding cosine similarity (ADR-017).

The real retrieval-quality implementation of application.ports.Retriever, the
way LlmReasoningEngine is the real ReasoningEngine — LexicalRetriever was the
placeholder. Fixes the consistency blocker behind ADR-016: lexical TF-cosine is
language-blind and reformulation-sensitive (a vaccine question failed to surface
the vaccine paper at all, 0 chunks), so paraphrases retrieved different chunks →
different documents → jumpy confidence. Embeddings match on meaning, so the same
question phrased differently lands on the same documents.

Cost/latency: the question is embedded per call (one vector). Chunk vectors are
precomputed at ingest and carried on IngestedChunk.embedding, so retrieval is
just a matrix dot product — no per-query model passes over the corpus. If a
chunk arrives without an embedding (older corpus, embedder swapped), its text is
embedded on the fly so ranking never silently drops it; run the backfill script
to make that path cold. All vectors are L2-normalized, so cosine == dot product.
"""

from __future__ import annotations

import numpy as np

from app.application.ports import Embedder, IngestedChunk, RetrievedChunk


class EmbeddingRetriever:
    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder

    @property
    def version(self) -> str:
        # Ties the ranking in a RetrievalTrace to the exact model that produced
        # it (ADR-017 step 2) — a re-embed with a different model is a new version.
        return f"embedding-cosine-{self._embedder.version}"

    def retrieve(
        self,
        question: str,
        chunks: tuple[IngestedChunk, ...],
    ) -> tuple[RetrievedChunk, ...]:
        if not chunks:
            return ()

        query_vec = np.asarray(self._embedder.embed_query(question), dtype=np.float64)

        # Fill any missing chunk vectors in one batched call (fast path: none).
        missing = [c.text for c in chunks if c.embedding is None]
        computed: dict[int, tuple[float, ...]] = {}
        if missing:
            filled = self._embedder.embed_documents(missing)
            it = iter(filled)
            for i, c in enumerate(chunks):
                if c.embedding is None:
                    computed[i] = next(it)

        matrix = np.asarray(
            [
                np.asarray(c.embedding if c.embedding is not None else computed[i])
                for i, c in enumerate(chunks)
            ],
            dtype=np.float64,
        )
        scores = matrix @ query_vec  # normalized vectors → cosine similarity

        scored = [
            RetrievedChunk(
                document_id=c.document_id,
                page=c.page,
                chunk_id=c.chunk_id,
                text=c.text,
                score=float(scores[i]),
            )
            for i, c in enumerate(chunks)
        ]
        return tuple(sorted(scored, key=lambda c: c.score, reverse=True))
