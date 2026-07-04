# ADR-008: Analyzer Pipeline as the Extensibility Point for Future Agents

**Date:** 2026-06-27
**Status:** Proposed — design only. Not implemented; not part of the walking skeleton.

---

## Context

Beyond confidence, the platform will grow new responsibilities that all share a
shape: *read an Investigation, assess it, emit structured findings*. Concrete
near-future examples raised by the team:

- a **data-correctness agent** that checks whether the evidence is actually right;
- a **monitor agent** that watches investigations over time for some condition.

If each of these is bolted into the use-cases ad hoc, the application layer
becomes a tangle as the number of checks grows. We need one logical seam that
new "agents" plug into without disturbing existing ones.

## Decision

Introduce an **Analyzer**: a component that reads an Investigation (read-only)
and returns a structured result (findings / flags / scores). After the
ReasoningEngine produces evidence and a draft conclusion, a **pipeline** of
analyzers runs in sequence before the investigation is finalized.

```
ReasoningEngine  → produces evidence + draft conclusion        (WHAT was decided)
      ↓
Analyzer pipeline → assess the result                          (HOW good / IS it correct)
      ├─ ConfidenceModel        (deterministic, domain)
      ├─ DataCorrectnessAgent   (future, LLM-backed → infrastructure)
      └─ <future monitor / others>  (appended to the list)
      ↓
finalize → persist
```

The **ConfidenceModel is itself an analyzer** (or a domain service of the same
family) — confidence is not special-cased, it is the first member of a general
mechanism.

Layering rule (mirrors how the domain already stays free of Postgres):

- **deterministic, no outside world → `domain/`** (confidence factors, pure checks);
- **orchestration (order, wiring) → `application/`** (the pipeline + the `Analyzer` and `ConfidenceModel` ports);
- **anything reaching outside (LLM, DB, network) → `infrastructure/`** (LLM-backed analyzers live here, behind the `Analyzer` port).

Proposed structure (for when it is built):

```
domain/
  confidence/        # ConfidenceModel + factors/ (one file per factor)
  analysis/base.py   # Analyzer + Finding interfaces, pure analyzers
application/
  pipeline.py        # runs reasoning → analyzers → confidence → finalize
infrastructure/
  analyzers/         # LLM-backed agents, e.g. data_correctness.py
```

## Rationale

- **One seam, many agents.** Adding an agent = add a class implementing
  `Analyzer` + register it in the pipeline. Existing analyzers are untouched
  (Open/Closed).
- **Clear separation that survives growth.** "Produce" (reasoning) vs "assess"
  (analyzers) vs "persist" vs "present" are different layers; new checks land in
  a predictable place instead of swelling the use-cases.
- **Consistent with existing architecture.** Same port/adapter discipline that
  keeps the domain unaware of PostgreSQL keeps it unaware of LLM agents.

## Consequences

**Positive:**
- Future agents (data-correctness, others) have an obvious, isolated home.
- Deterministic checks stay testable in the domain; LLM checks stay swappable in infra.
- The pipeline is an explicit, inspectable list — easy to reason about and audit.

**Negative / trade-offs:**
- A pipeline abstraction is more indirection than inline calls; only worth it
  because multiple analyzers are coming.
- Ordering / dependency between analyzers will need rules once there are several.

**Out of scope (deliberately):**
- The **monitor that watches across many investigations over time** has a
  different lifecycle (a scheduled job reading stored investigations), not a
  per-investigation pipeline step. It gets its own entry point later.
- No implementation now: the walking skeleton keeps its current inline
  `_finalize`; this ADR only fixes the direction.

**Related decisions:**
- [ADR-001](ADR-001-investigation-aggregate-root.md) — analyzers read the aggregate, never bypass it.
- [ADR-007](ADR-007-confidence-model-v2.md) — confidence is the first analyzer.
