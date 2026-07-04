# Demo v1 — Walking Skeleton

**Date:** 2026-06-27
**Status:** Design (approved direction)
**Source:** YC office-hours session

---

## Goal

Build the first version of DecisionAI as a **walking skeleton**: a thin
end-to-end slice that runs on the **real Domain Layer and Application Layer**,
with minimal UI and a hybrid (scripted + real) AI layer.

The demo must land one "wow" moment for an audience of startup founders who
complain that **AI decisions are opaque** — and every component built must
remain part of the final architecture, not a throwaway prototype.

## Target audience & the pain we hit

Founders frustrated that modern AI gives answers without showing how they were
produced. They have seen chain-of-thought and citations; those are static and
cannot be argued with.

Two distinct pains exist. v1 targets **opacity** (not scope-vs-accuracy
degradation, which the current domain model does not address).

## The "wow" moment (the hook everything serves)

One continuous gesture:

1. AI produces a conclusion with a confidence score.
2. Evidence is listed, including **rejected** evidence (greyed, with a reason).
3. The viewer clicks rejected evidence: **"why was this thrown out?"** -> reason shown.
4. They disagree: **"include it and re-run"** -> one button.
5. **Side-by-side**: original conclusion (left) vs new branch (right), with the
   confidence delta (e.g. 0.82 -> 0.61) and what changed in the conclusion text.
   The original is preserved (immutability).

This is the first time the viewer **argues with an AI and sees the decision change
transparently**. ADR-004 (immutability) and ADR-005 (branching) are the mechanics
of this gesture, not abstract architecture.

## Core architectural principle

> The demo scenario runs **through the real aggregate and real use-cases**. The
> only non-real thing on the wow-path (challenge -> branch -> compare) is the
> implementation behind the `ReasoningEngine` port. Replacing the stub with a
> live LLM means swapping one implementation behind an interface — the
> architecture does not change.

## Vertical slice for v1

One Investigation, one challenge type (**include rejected evidence**), one
branch, one compare screen. That is the entire slice.

## Minimal component set

### Domain Layer — all real, no stubs (this is the foundation)

- **Investigation** (aggregate root): question, hypotheses[], evidenceRefs[],
  conclusion, status, parentId (branchOf), createdAt
- **InvestigationQuestion** (VO): text, assumptions, constraints
- **Hypothesis** (VO): statement
- **EvidenceRef** (VO): reference to EvidenceSource + verdict
  (accepted | rejected | contradicts) + reason + relevance
- **EvidenceSource** (referenced entity): id, title, excerpt (ADR-003)
- **Conclusion** (VO): text + supportingEvidenceIds + Confidence
- **Confidence** (VO): 0..1

Operations on the aggregate:
- `complete()` — fixes the conclusion; afterwards immutable (ADR-004)
- `challenge(IncludeRejectedEvidence)` -> Investigation — creates a **branch**:
  new Investigation with parentId, same context, evidence moved to accepted (ADR-005)

Invariant: a conclusion must have >= 1 supporting evidence (ADR-001).

### Application Layer — real orchestration

- **CreateInvestigation** (use-case)
- **ChallengeInvestigation** (use-case): calls `challenge()`, persists branch,
  re-queries ReasoningEngine for the new conclusion
- **CompareInvestigations** (use-case): diffs two aggregates -> comparison model
  (evidence added, confidence delta, conclusion text change)
- **ReasoningEngine (PORT)** — the most important seam. Interface:
  `(question, evidenceSet, assumptions) -> (hypotheses, verdicts, conclusion, confidence)`
- **DecisionGraphProjection**: generates the graph from the aggregate (ADR-002) — may slip to v1.1

### Infra / Adapters — stubs live here

- **ScriptedReasoningEngine**: canned output for the stage (reliable, won't break)
- **LlmReasoningEngine**: real, structured JSON output
- (hybrid = a router between the two)
- **InMemoryInvestigationRepository**: persists aggregate + branches (JSON file later)
- **SeededEvidenceStore**: small demo corpus (5-10 pieces)

### UI — minimal, but real interaction on the wow-path

- **InvestigationView**: question, conclusion + confidence, evidence list
  (accepted/rejected with reason)
- **ChallengeAction**: on rejected evidence — "include + re-run"
- **CompareView**: side-by-side original vs branch + confidence delta + what changed

## Real vs stub in v1

| Component | v1 | Path to final |
|-----------|-----|---------------|
| Domain Layer | real | unchanged |
| Application use-cases | real | unchanged |
| ReasoningEngine (port) | real interface | unchanged |
| ReasoningEngine (impl) | scripted + 1-2 real questions | grows to full LLM |
| Repository | in-memory / JSON | real DB, same port |
| EvidenceSource | seed corpus | ingestion of thousands of reports |
| UI | 3 screens | grows |

## Explicitly deferred (not now — to avoid drowning)

Real corpus ingestion, thousands of reports, MCP, auth, second domain, evidence
dedup/freshness, branch merge, other challenge types (change assumptions,
alternative hypothesis — same `Challenge` abstraction, different implementations),
Decision Graph may slip to v1.1.

## How this maps to Roadmap Phase 1

This walking skeleton is the concrete cut of Phase 1. It delivers the
Investigation aggregate, evidence traceability, conclusion-with-evidence, and
the challenge/branch/compare experience — proving the architecture while
producing a demonstrable wow moment.

## The assignment (next real action)

Before writing any framework code: **write the `ReasoningEngine` port interface
and the `ScriptedReasoningEngine` for exactly one investigation** (one question,
its hypotheses, evidence with one rejected item, a conclusion + confidence) and
the branch produced by including that rejected item (with a different confidence).

If you can express both the original and the branched result as data behind that
one interface, the domain model is validated and the rest is build-out. If you
can't, the domain model needs another pass before any UI.
