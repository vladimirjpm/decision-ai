# ADR-010: Investigation Execution Record & Operational Telemetry

**Date:** 2026-06-27
**Status:** Proposed

---

## Context

The platform has evolved from an explainable-AI demo into a Decision
Intelligence Platform. It already explains three dimensions of a decision:

- **Decision** — what was concluded;
- **Evidence** — what was used, rejected, and why;
- **Confidence** — how the score was computed (deterministic breakdown).

A fourth dimension is missing: **operational explainability** — *what it took to
produce the decision* (duration, model/LLM calls, retrieval, tokens, cost).

This is part of explainability, not monitoring. But it has a different
epistemology from the other three: Decision/Evidence/Confidence are **recorded
or derived facts**, whereas cost is an **estimate**. The architecture must keep
that distinction visible rather than presenting an estimate as a billed fact.

A second realisation shaped this ADR. Capturing "how a decision was produced" is
not really about telemetry — it is about the **execution** behind the
investigation. Today there is a single scripted `ReasoningEngine`. Tomorrow the
execution may become a hierarchy (planner → retriever → ranker → reasoner →
verifier → summariser), with retries and parallel steps. We must not design
telemetry around today's single-engine execution and then redesign it later.

The key distinction we draw:

- **Execution Model** — *how* the system orchestrates reasoning (control flow,
  agents, retries, parallelism). This is a large, separate decision that should
  be discovered empirically, not declared up front.
- **Execution Record** — *what actually happened* during one concrete run,
  recorded post-factum as a tree of operations (spans).

Telemetry is a **projection of the Execution Record**, not an independent
concern, and not tied to any particular Execution Model.

## Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **Telemetry as flat fields on the result** | Trivial now | Loses per-operation attribution; breaks on multi-agent; cost can't be re-priced |
| **Telemetry inside the Investigation aggregate** | One object | Pollutes pure domain with infra/vendor concepts; no domain invariants to enforce; violates provider-neutrality |
| **Define the full Execution Model now** | "Future-proof" | Premature commitment to a speculative pipeline with zero real data; violates walking-skeleton discipline |
| **Execution Record (span tree) + telemetry as projection** | Orchestration-agnostic; survives multi-agent; free at MVP (single root span); domain untouched | One extra table + a recorder port |

## Decision

1. **The primary concept is the `ExecutionRecord`, not Telemetry.** Telemetry,
   Cost and Metrics are **projections** derived from it.

2. **`ExecutionRecord` is an immutable span tree** recorded post-factum: a set
   of operations, each with a type, an optional parent operation, timing, and a
   provider-neutral usage report. A single scripted run is a tree of **one root
   span**; a future multi-agent pipeline writes the same format with a deeper
   tree. The format is **orchestration-agnostic**.

3. **The Execution Model is explicitly out of scope.** ADR-010 commits only to
   the *record format*, not to how reasoning is orchestrated. **ADR-012 —
   Investigation Execution Model** is reserved for when a real
   planner/retriever/reasoner pipeline is built.

4. **The domain `Investigation` aggregate does not change.** The
   `ExecutionRecord` is **owned by** an investigation (keyed by its id, queryable
   by `investigation_id` / `branch_id`) but is **not part of the aggregate**
   (ADR-001 stands; Investigation remains the root). Recording happens in the
   application layer via an `ExecutionRecorder` port; raw usage is reported by
   infrastructure adapters through the `ReasoningEngine` port.

5. **What is recorded vs derived is the engine's property, captured by a
   criterion, not a fixed list.** Rule: *persist only what the engine that
   produced the run cannot reproduce.* Counts derivable from the Investigation
   aggregate (evidence candidates, final evidence count) remain **generated
   views** (ADR-002) and are **not** stored. Non-reproducible facts (duration,
   model name, engine/pipeline versions, tokens, LLM/embedding/retrieval calls,
   cache stats) are recorded.

6. **Usage is a recorded fact; cost is a cached projection.** Tokens and calls
   are recorded. Monetary cost = `usage × pricing_table_version`, stored as a
   **cached, re-computable** value — never as an absolute billing fact. This
   reserves room for a future `actual_cost` reconciled against provider billing.

7. **Cost is always presented as `estimated`, with its `pricing_table_version`.**
   This is a representation invariant, protecting enterprise trust when finance
   reconciles against provider invoices.

8. **An `execution_fingerprint` captures the configuration that produced the
   run** — a single structured key/value bag (e.g. `engine_version`,
   `pricing_table_version`, and later `prompt_version`, `embedding_model`,
   `retrieval_strategy`, `orchestration_version`). One slot instead of a column
   per version, so the schema does not churn as the pipeline grows.

9. **Provider-neutral by construction.** Adapters report raw `UsageReport`
   (model name, tokens, calls) — never dollars. A `CostCalculator`
   (infrastructure, with a versioned pricing table) converts usage to a
   `CostEstimate`. The domain never sees vendor pricing.

10. **Decision Diff consumes telemetry as a separate register.** It joins each
    branch's `ExecutionRecord` summary to expose cost / duration / token deltas,
    enabling "was the extra cost worth the confidence gain?" (confidence
    efficiency). Operational comparison is a **distinct, progressively disclosed
    layer**, not interleaved with the epistemic (evidence/confidence) diff.

## Abstractions

- `ExecutionRecord`, `ExecutionOperation` (span), `ExecutionSummary` — the record
  and its aggregate projection (application + persistence).
- `UsageReport`, `ModelUsage`, `RetrievalUsage` — provider-neutral usage at the
  `ReasoningEngine` port (application/ports).
- `ExecutionRecorder` — application-layer collaborator that the orchestration
  writes spans into; an **accumulator passed down the call tree**, not a
  receive-once object.
- `CostCalculator`, `CostEstimate` — infrastructure; pricing table lives here.
- `InvestigationTelemetry` — the queryable summary projection (cost, duration,
  totals) used by the panel and Decision Diff.

## Rollout

- **MVP-0** (no migration, reversible): `UsageReport` seam on the engine port
  (scripted returns empty); a single root `ExecutionOperation`; telemetry in the
  API response (real `duration` on POST, `engine_version`, reference to
  `confidence_model_version`, derived evidence counts, `cost = 0` marked
  estimated); an "Investigation Metrics" panel in the Workspace.
- **MVP-1** (target): persist the `ExecutionRecord` summary (write-once,
  immutable) via an Alembic migration following the existing mapping pattern;
  surface cost / duration deltas in Decision Diff. Real `duration` survives
  reload only from here on.
- **Future**: real LLM / RAG / embedding adapters fill `UsageReport`; deeper span
  trees from multi-agent orchestration (per ADR-012); `actual_cost`
  reconciliation; budget policies.

## Consequences

**Positive:**
- Operational cost becomes a first-class, auditable, comparable explainability
  pillar alongside Decision, Evidence and Confidence.
- The record format survives the move to multi-agent / RAG without redesign —
  today's single engine is a one-node tree.
- Domain stays pure; swapping in a real LLM touches only the adapter.
- Costs remain re-explainable and re-pricable (usage + pricing version).

**Negative / trade-offs:**
- One extra table and a recorder port; a read-model join in Decision Diff.
- Cost is an estimate and must be labelled as such everywhere it appears.
- The Execution Model remains undefined (deliberately) — ADR-012 is owed.

## Related

- [ADR-001](ADR-001-investigation-aggregate-root.md) — Investigation remains the
  aggregate root; ExecutionRecord is owned by it, not part of it.
- [ADR-002](ADR-002-decision-graph-generated-view.md) — derivable metrics stay
  generated views; only non-reproducible facts are recorded.
- [ADR-004](ADR-004-immutable-investigations.md) — the ExecutionRecord is
  write-once and immutable, consistent with investigation immutability.
- [ADR-006](ADR-006-explainability-first.md) — operational transparency is the
  fourth pillar of explainability.
- [ADR-011](ADR-011-challenge-taxonomy.md) — argued challenges are the first
  interaction with real model usage (operational cost).
- **ADR-012 (reserved)** — Investigation Execution Model.
