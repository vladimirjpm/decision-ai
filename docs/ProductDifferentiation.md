# Product Differentiation — What DecisionAI Actually Is

> **Read this first.** This is the load-bearing product decision. Everything
> else — the confidence model, the UI, the engine — is downstream of it.

## The thesis

**DecisionAI is not a new confidence algorithm. It is an operating system for
decision-making.**

In this system, **confidence is one output among many — not the product.** The
product is the scaffold that makes a decision *trustworthy*:

1. **Traceability** — every claim links to the specific evidence that produced it.
2. **Branching / Challenge** — disagree, include a rejected source or remove one,
   and get a new branch showing how the decision changes.
3. **Explainability** — not just the result, but a reproducible breakdown of *why*
   each input has the value it has.
4. **Reproducibility** — a completed investigation can always be replayed.
5. **Auditability** — the full history is immutable; nothing is silently
   overwritten ([ADR-004](ADR/ADR-004-immutable-investigations.md)).
6. **Operational cost** — what it took to produce the decision: tokens, model
   calls, retrieval, duration, estimated cost
   ([ADR-010](ADR/ADR-010-investigation-execution-record.md)).

## Why the confidence *formula* is a commodity

Classic scoring methods — equal-weight average, weighted coefficients,
probability×impact matrices — are all the **same kind of thing**: formulas that
*aggregate already-given scores*. They differ only in arithmetic. They all
assume the inputs (e.g. "regulation risk = 80%") are given and trustworthy, and
they answer only one question: *"given the scores, what's the total?"*

None of them answers the questions that actually decide whether you can trust a
decision:

- Where did each input come from? (evidence)
- Why exactly that value? (derivation)
- What changes if I disagree? (challenge)
- Is the record preserved and auditable? (immutability)
- What did it cost to produce? (operational footprint)

**That gap is the product.** Any of those classic formulas could be our roll-up
rule and *nothing* about our differentiation would change. The formula is a line
item inside "Show calculation details," not the innovation.

## The metaphor

A classic scoring method is a **calculator**. DecisionAI is a **courtroom**.

The calculator computes a number. The courtroom establishes *why you should
believe* the number: it presents evidence, allows cross-examination (challenge a
source and re-run), and keeps an immutable record. The calculator can sit
*inside* the courtroom — but the courtroom is not about arithmetic.

This is also why "an LLM with a nice UI" is not a competitor: a fluent answer
with no traceable evidence, no challenge mechanic, no audit trail and no cost
accounting is exactly the black box this platform exists to replace
([ADR-006](ADR/ADR-006-explainability-first.md)).

But state the claim honestly: we **do not eliminate the black box** — the model
still decides, internally, whether a source supports or contradicts a claim. We
**reduce it and make its outputs contestable, traceable, and reproducible.** For
the point-by-point contrast with adjacent approaches (the black-box problem,
"calculator with weights," Decision Intelligence, feedback-adaptive confidence),
see [CompetitiveComparison.md](CompetitiveComparison.md).

## What this means for development focus

- **Keep the confidence model "good enough and defensible," then stop.** The
  current model is `v2`: a neutral 0.50 prior ("uncertainty / no evidence yet"),
  evidence-driven adjustments, capped below 100% (the platform never claims
  certainty), and versioned so old scores stay attributable. "Not the main
  innovation" does **not** mean "leave an indefensible constant" — it means reach
  a defensible resting point and move on.
- **Do not over-invest in finding the "perfect 80%."** A factor/weighted
  scorecard (`v3`) is a possible future refinement, to be revisited only if a
  real problem appears — not a prerequisite.
- **Invest in the moat instead:** depth and robustness of traceability,
  branching/challenge, explainability, reproducibility, auditability, and
  operational cost. These are what a weighted average in a spreadsheet — or an
  LLM with a chat box — fundamentally cannot copy.

## How the architecture already embodies this

The codebase is already shaped by the thesis, so this is a focus decision, not a
re-architecture:

- `confidence_model` is a **swappable, versioned module**, not the core.
- `Investigation` is the immutable source of truth (the aggregate root).
- `comparison` / branching and `ExecutionRecord` / telemetry are **separate
  projections** over that aggregate — confidence sits beside them as a peer,
  never above them.
