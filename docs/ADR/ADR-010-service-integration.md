# ADR-010: Service Integration (Being Consumed by Other Systems)

**Date:** 2026-06-27
**Status:** Proposed — deferred. Placeholder to keep this concern separate from evaluation ([ADR-009](ADR-009-integration-and-evaluation-against-reality.md)).

---

## Context

Letting another system *consume* DecisionAI (submit a question, get a traceable
decision back) is a real future need — but it is a **different concern** from
running on real evidence or testing decisions against reality (ADR-009). The
independent review (see
[architecture-reviews/2026-06-27-adr-009-integration-eval.md](../architecture-reviews/2026-06-27-adr-009-integration-eval.md))
flagged that bundling service concerns into ADR-009 would add operational surface
(auth, rate limiting, idempotency) that does nothing for the goal of *testing*
decisions, and dilute it. So they are split.

## Decision (direction only — not designed in detail yet)

When this is picked up, the service layer will cover:

- **Async investigation jobs** — real reasoning is slow: `submit → job id →
  status / webhook / poll`, not a synchronous response.
- **Auth** (API key / OAuth), rate limiting, **idempotency keys**.
- **`external_ref`** intake at creation (shared with ADR-009) to correlate
  requests with the caller's records.
- **Multi-tenancy** — the open decision from ADR-009 §9 (shared vs per-tenant
  evidence catalog; `tenant_id` on investigations) must be resolved here, before
  real external ingestion.
- Optionally, expose DecisionAI as an **MCP server** so AI systems consume
  investigations over a standard protocol (aligns with the Roadmap platform
  phase).

## Status / sequencing

Not now. Evaluation-against-reality (ADR-009) and the calibration MVP come first;
there is no value in a service API before the engine and its trust mechanism are
proven. This ADR exists so the separation is explicit and the service concerns
have a home when needed.

## Related

- [ADR-009](ADR-009-integration-and-evaluation-against-reality.md) — evaluation & real-evidence reasoning (the prerequisite work).
- [Roadmap.md](../Roadmap.md) — Phase 5 + platform direction.
