# ADR-021: Reasoner-Driven Iterative Retrieval

**Date:** 2026-07-04
**Status:** Implemented + validated live (2026-07-04). Dev re-baseline (Opus
4.8, 23 cases, gold v5): 21 PASS · 0 FAIL · 2 XFAIL (dup-*), 0 regressions;
hop-001 PASSES for the first time — verdict cites both hop facts @0.99
(evidence-based, not absence-based). Holdout v2 LIVE (aggregate): effective
7/8 + known dup gap — hop-h01 XPASSed (multi-hop closed on holdout too,
un-xfailed blind); the single FAIL (ent-h01) was gold brittleness, rotated
per protocol (→ holdout v3). Side effects observed: neg-001 un-xfailed
(second directive chunk now accepted → 0.65 medium); noe-003 shifted from
refusal to a grounded contrastive rejection (accepted_max dropped from gold,
guard = confidence band; see README ledger).

---

## Context

The controlled regression corpus (ADR-019) pinned a measured architecture gap:
**single-shot retrieval cannot answer multi-hop questions whose hop-2 document
shares no vocabulary with the question.** Case hop-001 — *"Does Project Helios'
flight-control vendor currently meet Meridian's security certification
requirement?"* — needs two facts: the vendor register maps Helios → Cobalt
Systems (hop 1, retrievable), and a news item reports Cobalt's ISO 27001
certification lapsed (hop 2). The hop-2 document talks about "Cobalt" and
"lapsed"; the question talks about "Helios" and "requirement". No embedding of
the *question* ranks the hop-2 chunk into top-K, ever — this is structural, not
a tuning problem (measured 2026-07-03, BGE-small, top_k=8).

A corollary surfaced after ADR-020: with the hop-2 fact invisible, the reasoner
answers hop-001 **from the absence of evidence** ("no evidence the vendor meets
the requirement") at 0.99 confidence — the right verdict on the wrong basis.
An auditable decision system must not accept "right answer, wrong basis": the
gold case requires both facts to be cited in-play, and stays failed until the
system actually sees the lapse fact.

## Decision

**The reasoning engine may request one bounded round of follow-up retrieval,
and the application layer executes it.** The reasoner is the component that
knows *what is missing* — the follow-up query is an explicit, recorded,
human-readable investigation step, which is exactly the explainability-first
shape (ADR-006) this product is built around.

Mechanics (one round, hard caps):

1. Hop 1 unchanged: retrieve top-K for the question, hand chunks to the
   reasoner — with the offer `allow_followup=True` when a follow-up budget is
   configured and the corpus is non-empty.
2. The reasoner returns its normal full result **plus** `followup_queries`
   (0–N short search queries). Empty = it could answer; the hop-1 result is
   final and the cost is identical to today (one model call).
3. If non-empty: the orchestrator runs each query (capped at
   `retrieval_followup_queries_max`, top `retrieval_followup_top_k` each)
   through the same Retriever port, merges the new chunks with hop-1 chunks
   (dedup by chunk_id, hop-1 wins), and calls the reasoner once more with
   `executed_followups=<the queries>` — the prompt states this is the final
   pass and it must conclude from what it has.

Prompt rules added (the absence trap): *do not conclude from the absence of
information while a targeted follow-up query could plausibly surface the
missing fact — request the follow-up instead.* Genuinely absent topics
(no-evidence cases) then cost one extra pass and still conclude
"insufficient evidence" correctly.

### Alternatives rejected

- **Separate LLM planner call before reasoning** — pays an extra model call on
  every investigation, including the single-hop majority; and it plans before
  seeing what the reasoner actually finds insufficient.
- **Pseudo-relevance feedback (query = text of top hop-1 chunks)** — $0 and
  deterministic, but noisy and unexplainable: "this document was similar to
  another chunk" is not an investigation step a user can challenge. The moat
  is traceability, not recall tricks.

### Contract changes

- `ReasoningResult.followup_queries: tuple[str, ...] = ()` (ports.py).
- `ReasoningEngine.reason(..., allow_followup: bool = False,
  executed_followups: tuple[str, ...] = ())` — both defaulted; the scripted
  engine accepts and ignores them.
- Follow-up retrieval runs persist their own `RetrievalTrace` rows keyed
  `"{investigation_id}:followup:{n}"` — schema untouched (no migration); the
  hop-1 trace stays keyed by the investigation id. A `parent_trace_id` column
  is deferred until a UI needs to render hops.
- Second reasoning call is recorded as its own telemetry span with op_type
  suffix `.followup` (ADR-010 attribution; cost of the extra call is visible).
- Config: `retrieval_followup_queries_max` (0 disables the whole mechanism),
  `retrieval_followup_top_k`.

### What deliberately does NOT change

- **Domain** — no aggregate, invariant, or confidence-model change. The final
  reasoning pass produces the same shapes as before.
- **Retriever port** — follow-up queries go through the exact same
  `retrieve(question, chunks)` contract.
- **Single-hop cost** — one model call, as today (the only delta is a short
  prompt section and an empty output field).
- **Challenges (ADR-005/011)** — branches get the same follow-up round;
  forced include/exclude directives are passed through both passes.

## Consequences

- hop-* cases become answerable **with both facts cited** — the verdict's
  basis is the actual evidence, not absence reasoning.
- Multi-hop investigations cost 2 model calls; no-evidence questions may also
  pay the second call (the model is told to prefer follow-up over
  absence-conclusions). This is correct behaviour, priced and visible in
  telemetry. **Measured 2026-07-04 (Opus 4.8/high, synthetic corpus):** the
  follow-up round adds ~21 s and ~$0.08 — hop-001 totals 44.0 s / $0.152
  (pass 1: 22.7 s / $0.076; follow-up pass: 21.3 s / $0.077, 10 merged
  chunks) vs single-hop control ctl-001 at 16.4 s / $0.059. Single-hop cost
  is unchanged by construction (one call, same as before).
- Level-2 CI keeps the *single-shot* xfail pin on hop-001 (it measures the
  retriever component, and the gap there is real and permanent by design) and
  gains a `followup_probe` check: a pinned, measured assertion that the hop-2
  document IS reachable by the embedding retriever given a reasonable
  follow-up query. Level 3 (LIVE) verifies the loop end-to-end.
- Watch items: the model over-requesting follow-ups on answerable questions
  (cap + "leave empty if the chunks answer the question" instruction; watch
  call counts in telemetry), and loops are impossible by construction (the
  final pass may not request more retrieval).
