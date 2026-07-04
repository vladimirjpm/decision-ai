# ADR-011: Challenge Taxonomy — Override vs Argued Re-evaluation

**Date:** 2026-06-28
**Status:** Proposed

---

## Context

Today a challenge is a **deterministic override**: `IncludeRejectedEvidence` /
`ExcludeEvidence` force a source into or out of play and the engine re-runs
(ADR-005). This is enough for the Phase-1 scripted demo, but in audit terms it is
weak: a branch reads as *"confidence changed because the user insisted."* The
user is overriding the algorithm, not reasoning with it.

For an enterprise decision platform whose moat is auditability and explainability
(see [ProductDifferentiation.md](../ProductDifferentiation.md)), the stronger and
truer interaction is: the user supplies a **counter-argument** ("this source
deserves more trust, because…"; or "this accepted source is less reliable than
you think, because…") and the system **re-evaluates its own position** in light
of it. The system stays the reasoner; the user is an interlocutor.

This also closes an explainability question we have not yet answered — *"how did
the decision change after a challenge?"* — with a real, recorded answer rather
than just "the branch is different."

## Guiding principle

> **A challenge is not an instruction to change the conclusion. It is additional
> reasoning input that the system evaluates independently and records
> immutably.**

This is the moat in one sentence: the user can *argue* with the system, but
cannot simply *force* it to reach a desired conclusion.

## Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **Override only** (force include/exclude) | Simple, deterministic, scriptable | User commands the result; weak audit story; cannot present an argument |
| **Argument sets the score directly** (user raises a source's relevance) | Easy to implement | Confirmation-bias-as-a-service: user argues toward a predetermined conclusion; destroys trust |
| **Argument as evaluated input** (system rules on it independently, records why) | The user can argue but not force; every challenge becomes auditable evidence; system can push back | Requires a real reasoner (LLM); more design |

## Decision

1. **Two tiers of challenge, both creating branches (ADR-005).**
   - **Override** — `IncludeRejectedEvidence` / `ExcludeEvidence`. Deterministic,
     no reasoning required. **Kept as-is** for the scripted demo.
   - **Argued Re-evaluation** — a new challenge carrying a user **argument**
     about a source's credibility. The higher tier of the same mechanic, not a
     replacement for Override.

2. **Argued Re-evaluation is bidirectional.** The user may argue to **raise**
   trust in a rejected/weak source, or to **contest** an already-accepted source
   (argue it down).

3. **The argument never changes the score directly.** The system independently
   **accepts, partially accepts, or rejects** the argument and **records the
   reason in the immutable audit trail** (ADR-004). The system must be able to
   *hold its ground* on a weak argument — that capability is the point.

4. **The argument targets source *credibility*, not relevance/score directly.**
   Credibility is a dynamic, argued source-reliability dimension; the system
   translates an accepted argument into a credibility change, which then flows
   credibility → relevance → verdict → confidence. The user argues about
   reliability; the *system* decides what that means numerically. (Connects to
   the future tier-based source weighting flagged as confidence `v3`.)

5. **Argued Re-evaluation is LLM-era only.** The scripted engine cannot judge a
   free-text argument; it must **not** be faked with canned responses — a forged
   "the system considered your argument" is worse than not having the feature.
   This is the first challenge that genuinely requires the real reasoner, and the
   first interaction that produces real model usage — so it is also where
   operational cost (ADR-010) first becomes meaningful.

6. **The challenge resolution becomes part of the record and the diff.** A branch
   created by an argued challenge stores `{argument, ruling (accepted/partial/
   rejected), reason, credibility_before/after}`. Decision Diff surfaces it as a
   distinct register: *"You argued X. The system raised credibility 0.30 → 0.55
   and the conclusion shifted because…"* — or *"…the system held its position
   because…"*.

## Domain shape (sketch, not implemented)

- A new challenge type in the existing Open/Closed taxonomy, e.g.
  `ReassessWithArgument(evidence_source_id, argument, direction)` where
  `direction` is *raise* or *contest*. It validates itself (source exists; for
  *raise* it targets a rejected/weak source, for *contest* an in-play one) and
  produces a branch assumption, exactly like the existing challenges — so
  `Investigation.branch()` stays generic.
- The `ReasoningEngine` port is generalized: alongside `forced_include /
  forced_exclude` it accepts the argument, and its result carries a
  `ChallengeResolution` (the independent ruling + reason + credibility delta).
- The resolution is persisted with the branch and projected into the comparison
  read-model.

## Consequences

**Positive:**
- The user can argue with the system but cannot force its conclusion — the core
  trust guarantee, and a genuine differentiator over scoring tools and "an LLM
  with a chat box."
- Every challenge becomes auditable reasoning evidence, deepening auditability
  and explainability.
- Answers "how did the decision change after a challenge?" with a recorded ruling.

**Negative / trade-offs:**
- Depends on the real reasoning engine; not available in the scripted Phase-1
  demo.
- Requires careful anti-manipulation design (the ruling + immutable record) so
  the feature does not degrade into confirmation bias.
- A new `credibility` dimension and a richer engine port + branch record.

## Related

- [ADR-004](ADR-004-immutable-investigations.md) — the argument and the system's
  ruling are recorded immutably; the original is never altered.
- [ADR-005](ADR-005-investigation-branching.md) — both challenge tiers create
  branches; this extends the taxonomy without changing `branch()`.
- [ADR-006](ADR-006-explainability-first.md) — argued challenges answer "how did
  the decision change after a challenge?".
- [ADR-010](ADR-010-investigation-execution-record.md) — argued re-evaluation is
  the first interaction with real model usage, exercising operational cost.
- **ADR-012 (reserved)** — Investigation Execution Model (the reasoner that makes
  Argued Re-evaluation possible).
