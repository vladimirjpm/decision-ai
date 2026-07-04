"""Deterministic lexical Retriever — the MVP placeholder (ADR-017 step 2).

Plain term-frequency cosine similarity, no embeddings, no external calls,
zero cost. This is to a real embedding-based Retriever what
ScriptedReasoningEngine is to LlmReasoningEngine: it proves the port and the
trace mechanics work, but it is not the retrieval-quality story — swapping in
a real embedding model is a later implementation of the same Retriever port,
not a new phase.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from app.application.ports import IngestedChunk, RetrievedChunk

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> Counter:
    return Counter(_TOKEN_RE.findall(text.lower()))


def _cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(a[term] * b.get(term, 0) for term in a)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


class LexicalRetriever:
    version = "lexical-tf-cosine-v1"

    def retrieve(
        self,
        question: str,
        chunks: tuple[IngestedChunk, ...],
    ) -> tuple[RetrievedChunk, ...]:
        query_terms = _tokenize(question)
        scored = [
            RetrievedChunk(
                document_id=chunk.document_id,
                page=chunk.page,
                chunk_id=chunk.chunk_id,
                text=chunk.text,
                score=_cosine(query_terms, _tokenize(chunk.text)),
            )
            for chunk in chunks
        ]
        return tuple(sorted(scored, key=lambda c: c.score, reverse=True))
