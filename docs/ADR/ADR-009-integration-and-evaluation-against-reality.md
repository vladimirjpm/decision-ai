# ADR-009: Evaluation Against Reality (and Real-Evidence Reasoning)

**Date:** 2026-06-27
**Status:** Proposed — design only. Not implemented; not part of the walking skeleton.
**Revised** after an independent cold-pass review — see
[architecture-reviews/2026-06-27-adr-009-integration-eval.md](../architecture-reviews/2026-06-27-adr-009-integration-eval.md).

> Scope note: this ADR now covers **running on real evidence** and **testing
> decisions against reality**. "Being consumed as a service" (async API, MCP,
> auth) is a *separate* concern split out into [ADR-010](ADR-010-service-integration.md),
> because it does not serve the goal of testing decisions and would only dilute it.

---

## Context

To matter beyond the demo, DecisionAI must (1) investigate real questions over a
real data source, and (2) be **testable against reality** — proving that its
decisions, and especially its *confidence*, hold up against known outcomes. The
core product promise is trustworthy confidence, so "80% confident" must be a
*measurable* claim, not a number.

The independent review confirmed the foundations are real in code (the
`ReasoningEngine` port, structural immutability, evidence-by-reference, an
engine-agnostic benchmark) but corrected several things this ADR originally got
wrong. This revision reflects the architecture we actually want.

## Decisions

### 1. `Outcome` is an evaluation-layer concern, not a domain entity

"Was the decision right?" is a *judgment about* an investigation, not part of it.
An outcome also arrives **after** completion (delayed truth), so attaching it to
the immutable aggregate would violate ADR-004.

- **`Outcome` lives in the evaluation/benchmark bounded context**, in its own
  store, keyed by `investigation.id` (+ `external_ref`). It never touches the
  aggregate.
- Outcome reconciliation (matching realized results to past decisions) is a
  **scheduled job**, not an analyzer step. (This corrects the earlier draft,
  which contradicted ADR-008 — the cross-time monitor has a job lifecycle, not a
  per-investigation pipeline lifecycle.)

### 2. `external_ref` on the aggregate — set at creation, immutable

A passive correlation handle linking a decision to the external system's record,
so decisions can later be joined to outcomes. It is an **input to
`Investigation.start()`**, immutable thereafter — never a post-hoc mutation of a
completed aggregate (ADR-004). `CreateInvestigation` must thread it through
(today the route hardcodes `DEMO_QUESTION` with no external context).

### 3. `EvidenceProvider` belongs to the reasoning engine (infrastructure)

Retrieval (RAG / vector / SQL) is reasoning-specific, so the provider is an
**infrastructure collaborator constructed into the LLM engine**, not a new
application port. The use-case stays `(repo, engine)`; the application layer
never learns about candidate-source plumbing. The aggregate boundary stays
protected because evidence only enters via `ReasoningResult → record_reasoning`
(ADR-001, ADR-003).

### 4. Reproducibility = replay the immutable investigation, not the LLM

Distinguish two things the earlier draft conflated:

- **Reproduce confidence** — deterministic *today*: the stored `ReasoningResult`
  (verdicts, relevances, conclusion) is immutable, and `confidence_model.py` is a
  pure function. A confidence backtest **replays the stored aggregate through a
  versioned confidence model** — the LLM is never re-invoked. (`temperature=0` is
  not reliably deterministic on hosted LLMs anyway.)
- **Reproduce reasoning** — *not* deterministic, so **snapshot it**: persist the
  model id (e.g. `claude-opus-4-8`), prompt/version, and the exact candidate
  `source_id` set. A cache keyed by (model, prompt, source-set) is a cost/replay
  convenience, not a correctness guarantee.

### 5. `confidence_model_version` is first-class

Every conclusion records which confidence model produced its score (a field on
`Conclusion` / `conclusions` + migration). Without it, a Brier score cannot be
attributed to a model version and v1-vs-v2 comparison (ConfidenceModel.md) is
dishonest. **Cheapest, highest-value gap — build it first, with the MVP.**

### 6. Confidence calibration is the headline evaluation metric

Accuracy alone is weak; **calibration** is the trust mechanism: when the system
says p, is it right ~p of the time? Measured with Brier score and reliability
bins over realized outcomes. This is a **second harness shaped differently** from
the current regression scorer — not a column added to it:

- dataset gains a realized `outcome` (correct / incorrect / not-yet-known),
  **distinct from `expect`** (what we assert the engine should do);
- a new scorer (`calibration.py`) computes Brier + reliability bins from the
  `(confidence, outcome)` pairs the runner already yields;
- a separate calibration report artifact (keep regression safety and calibration
  measurement as two harnesses sharing `runner.py`).

### 7. As-of evaluation / lookahead protection

A backtest must only see evidence that existed **as of the decision date**, or
calibration is fraudulent (the engine "knew" the future). The `EvidenceProvider`
query takes an as-of date; this connects to the Confidence v2 "Recency / as-of"
note (ConfidenceModel.md).

### 8. Provenance on evidence (for the provider path)

When a provider supplies a source, the `EvidenceRef` snapshot must capture
`retrieved_at` and ideally a source content hash, so "source state when the
decision was made" is recoverable vs the source today. Add these fields when the
provider lands (extends ADR-003's snapshot rationale).

### 9. Tenant isolation is a pre-ingest decision, not an API add-on

There is no `tenant_id`/`owner_id` anywhere today, and the shared
`evidence_sources` catalog (great for dedup, ADR-003) becomes a **cross-tenant
hazard** the moment real external data is ingested. Decide shared-vs-per-tenant
catalog and tenancy on Investigation **before** real ingestion. Flagged here;
resolved in ADR-010 / a tenancy ADR.

## Consequences

**Positive:**
- The trust mechanism (calibrated confidence) is provable on the deterministic
  engine *today*, with no LLM risk, and the same harness later measures the LLM.
- Clean layering: domain stays pure; outcomes/calibration live in eval; retrieval
  lives in the engine; service concerns live in ADR-010.

**Negative / trade-offs:**
- Two harnesses (regression + calibration) to maintain.
- Snapshotting model/prompt/source-set adds columns and storage.
- Delayed-truth lifecycle (outcomes arrive later) the eval store must model.

**Scope guard / build order (MVP first):**
1. Calibration loop in `backend/benchmark/` over the deterministic engine:
   `outcome` in the dataset, `calibration.py` (Brier + reliability bins), a
   calibration report section, plus persist `confidence_model_version`.
2. Later: `EvidenceProvider` + one adapter (+ provenance, as-of), `Outcome` store
   + reconciliation job, tenancy decision.
3. Separately: service integration — [ADR-010](ADR-010-service-integration.md).

**Related:**
- [ADR-001](ADR-001-investigation-aggregate-root.md), [ADR-003](ADR-003-evidence-reference.md), [ADR-004](ADR-004-immutable-investigations.md), [ADR-008](ADR-008-analyzer-pipeline.md)
- [ConfidenceModel.md](../ConfidenceModel.md), [Roadmap.md](../Roadmap.md) (Phase 2 benchmark, Phase 5 reasoning)
- Review: [architecture-reviews/2026-06-27-adr-009-integration-eval.md](../architecture-reviews/2026-06-27-adr-009-integration-eval.md)
