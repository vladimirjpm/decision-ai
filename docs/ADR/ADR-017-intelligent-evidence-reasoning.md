# ADR-017: Intelligent Evidence Reasoning — PDF Ingestion, Retrieval Trace, Real Reasoner

**Date:** 2026-07-01
**Status:** Proposed

---

## Context

The scripted engine (`ScriptedReasoningEngine`) hardcodes one evidence set for every
question. This was correct for Phase 1–4 (prove the domain, branching, and workspace work
end-to-end), but it blocks two things:

1. A real demo — the product's pitch is "AI investigates *your* documents," and there are
   no documents.
2. [ADR-016](ADR-016-decision-regression-lab.md) — the Regression Lab measures consistency
   across paraphrases, but on the scripted engine every paraphrase collapses to the same
   hardcoded spec. 100% consistency there proves nothing; it is a structural mock, not a
   demonstration.

An earlier split of this work into "retrieval infrastructure" and "reasoning engine" as
separate phases was considered and rejected: retrieval without a real reasoner has nothing
to demo (candidates and scores are not a verdict), and a reasoner without real retrieval is
still working on stubs. Splitting them defers the only thing worth showing — a working
PDF → evidence → verdict → why chain — past two phase boundaries instead of one.

## Guiding principle

> **One vertical slice: PDF in, verdict with a traceable reason out.** Ingestion,
> retrieval, and reasoning ship together as one phase, in the order the pipeline actually
> runs. Metadata and retrieval sophistication (entities, tags, reranking, versioned
> strategies) are extensions *within* this phase, sequenced after the first working slice —
> not a blocking prerequisite for it.

## Decision

### Ordered scope (each step consumes the previous)

**1. Minimal ingestion**

Store only what the reasoner needs to cite a source precisely: `document_id`, `page`,
`chunk boundary`, `chunk text`. No entity/topic/date extraction, no summaries, no tags, no
source-quality scoring in the first cut — those are Phase 5 extensions (see below), not
blockers.

**2. Minimal retrieval trace**

Embed chunks, retrieve top-K candidates with scores, persist the trace: `candidate chunks`,
`scores`, `retrieval strategy version`. No reranking, no metadata filtering, no configurable
strategy swapping yet — one fixed embedding model, one fixed top-K.

**3. `LlmReasoningEngine`** — the real `ReasoningEngine` port implementation (ADR-006).
Consumes the top-K candidates from step 2, no other data source. This is the step that
makes 1–2 demonstrable — until this lands, ingestion and retrieval are invisible plumbing.

**4. Evidence evaluation**

For each candidate the reasoner returns: `accept | reject`, `reason`, `linked hypothesis`,
`confidence impact`. This is the same `EvidenceItem.verdict` shape that already exists
(`accepted / contradicts / rejected`, `domain/investigation.py`) — the reasoner now
populates it from real retrieval instead of a hardcoded scenario.

**5. Multi-document verdict + full trace**

`Conclusion` synthesized across evidence from multiple documents, with the full chain
persisted end to end: PDF corpus → chunk mapping → retrieval candidates → selected/rejected
evidence → confidence calculation. This chain is what ADR-016's diff view reads from.

### Phase 5 extensions (post-MVP, still inside this phase — not deferred to another phase)

- Chunk metadata: entities, dates, topics, document type, source quality, summary, tags
- Ingestion versioning (re-ingest triggers a new version, old runs stay reproducible)
- Retrieval config versioning: embedding model, chunking strategy, top-K, reranking, index version
- Reranking strategy
- Metadata filtering alongside semantic retrieval

These extend steps 1–2 without changing the shape steps 3–5 depend on (chunk → candidate →
evidence), so they can land incrementally without breaking the working slice.

### Storage boundary — reconciling ADR-003

[ADR-003](ADR-003-evidence-reference.md) established: evidence references a source, it does
not duplicate its content into the aggregate. That boundary holds, but this ADR makes explicit
*where* the line is now that chunk text must exist somewhere for embedding and reasoning:

- PDF bytes and chunk text live in an evidence/document store (infrastructure layer),
  keyed by `document_id` / `chunk_id`.
- `EvidenceItem` in the domain stays a reference — `document_id`, `page`, `chunk_id`,
  `excerpt` — never the full chunk text, never the PDF.
- Domain remains pure Python (existing CLAUDE.md rule: no LLM calls in `domain/`); ingestion,
  embedding, and chunk storage are entirely `infrastructure/`.

### Retrieval trace as its own store

Same pattern as `ExecutionRecord` (ADR-010) and `NormalizationRun` (ADR-014): a separate,
immutable, write-once store per investigation run — not part of the `Investigation`
aggregate. It persists: original question, retrieval strategy version, candidate chunks +
scores, selected top-K, evidence used by the reasoner, evidence rejected with reason. This
is what answers "why did run A use different evidence than run B" without touching
`Investigation`'s immutability (ADR-004).

## What NOT to do in this phase

- Knowledge graph — deferred; multi-document reasoning does not require it for MVP
- Full enterprise metadata catalog (entities/tags/quality scoring) before the reasoner ships
- Reranking or configurable retrieval strategies before the fixed top-K path is proven
- Any of this inside `domain/` — ingestion, embedding, and the LLM call are infrastructure

## Success criteria

A user can answer, from the UI, for any investigation:

- Which exact PDF pages influenced this conclusion?
- Why was source X selected in one run but not another?
- Did retrieval change, reasoning change, or both?
- Did a critical source disappear?
- Is a differing result a real change or pipeline instability?

The last two questions are answered by ADR-016 running on top of this pipeline, not by this
ADR directly.

## Consequences

**Positive:**
- One coherent demo flow instead of two disconnected phases
- Unblocks ADR-016 with a real signal (see that ADR's revision below)
- `ReasoningEngine` port pattern proves itself exactly as designed — this is the swap, not
  a new abstraction
- ADR-003's boundary is preserved and made precise, not violated

**Negative / trade-offs:**
- Still the largest phase in the roadmap by scope; the ordered-steps structure is the
  mitigation, not a guarantee — each step must ship independently reviewable
- Fixed embedding model / no reranking in MVP means retrieval quality is capped until
  Phase 5 extensions land
- Real LLM calls introduce cost and latency that the scripted engine never had —
  `ExecutionRecord` (ADR-010) already tracks this, but budgets/limits are not yet decided

## Implementation update — semantic retrieval (2026-07-02)

Step 2 shipped its MVP with a **lexical** placeholder (`LexicalRetriever`,
term-frequency cosine) rather than the embeddings this ADR named — deliberately,
to prove the port and trace mechanics with zero dependencies, exactly as
`ScriptedReasoningEngine` stands in for `LlmReasoningEngine`. That placeholder is
now replaced by the real semantic implementation of the same `Retriever` port:

- **`EmbeddingRetriever`** (`infrastructure/retrieval/embedding_retriever.py`) —
  cosine similarity over dense vectors. No use-case or domain change; it is the
  swap the port was designed for.
- **`Embedder` port** (`application/ports.py`) with **`FastEmbedEmbedder`**
  (`infrastructure/embedding/`) — a local ONNX model (fastembed / BGE-small-en-v1.5).
  Local by choice: $0, offline after a one-time model download, deterministic, so
  eval levels 1–2 stay CI-safe. A hosted embeddings API (e.g. Voyage) is a later
  implementation of this same port. Selected via `DECISIONAI_RETRIEVER`
  (`embedding` default | `lexical`), the same pattern as `reasoning_engine`.
- **Vector storage** — a nullable `embedding` JSON column on `chunks`
  (migration 0009). Vectors are computed once at ingest and brute-forced in
  numpy at query time; at this corpus scale (~a few thousand chunks) this beats
  standing up pgvector, and it works identically on the SQLite eval harness.
  `scripts/backfill_embeddings.py` fills vectors for pre-existing chunks.

**Why this was the priority (the ADR-016 blocker).** Measured on the eval corpus,
lexical retrieval was language-blind: a vaccine question surfaced **0** chunks
from the vaccine paper, a prevalence question missed the prevalence meta-analysis
entirely, and an epidemiology question dragged in off-topic symptom papers as
noise. Embeddings match on meaning: those questions now surface their papers
(8/8 top chunks for the vaccine question) and the epidemiology question is cleanly
single-source. Two permanent level-2 regression cases (`vaccine_effectiveness`,
`prevalence_longcovid`) encode these recall wins. **Honest caveat:** on a corpus
where several papers genuinely answer the same symptom question, paraphrase
doc-set overlap (Jaccard) is not uniformly higher for embeddings — lexical's
apparent stability there is topical rigidity, the very mechanism that made it miss
the vaccine paper. Semantic *recall and precision* are the clear, decision-relevant
wins; see `project-embeddings-retriever` memory and ADR-016 for the before/after.

## Related

- [ADR-002](ADR-002-decision-graph-generated-view.md) — computed projection pattern, same shape as retrieval trace
- [ADR-003](ADR-003-evidence-reference.md) — reference boundary, reconciled above
- [ADR-004](ADR-004-immutable-investigations.md) — investigations stay immutable; retrieval trace is a separate store
- [ADR-006](ADR-006-explainability-first.md) — `ReasoningEngine` port this phase implements
- [ADR-010](ADR-010-investigation-execution-record.md) — write-once store pattern for retrieval trace
- [ADR-016](ADR-016-decision-regression-lab.md) — consumes this phase's output; revised alongside this ADR
- [Roadmap.md](../Roadmap.md) — Phase 5
