# How We Differ — DecisionAI vs Adjacent Approaches

Companion to [ProductDifferentiation.md](ProductDifferentiation.md). That doc
states *what we are*; this one contrasts us with the approaches people will
compare us to, so the distinction stays sharp and honest.

## Honesty first — the black box

We **do not** claim "DecisionAI has no black box." That would be false and a
technical stakeholder would puncture it immediately: the underlying model still
decides, on its own, whether a source *supports* or *contradicts* a claim, or is
*70% relevant*. Those per-source judgments are an opaque, model-internal step.

The precise, defensible claim is:

> **We do not eliminate the black box completely. We reduce it and make its
> outputs contestable, traceable, and reproducible.**

We shrink the box (structured investigation instead of one opaque answer) and
wrap whatever opacity remains in a scaffold that can be inspected, challenged,
replayed, and audited. The honesty *is* the product: we never ask you to trust an
unexaminable number.

## The comparisons

### 1. The "black box problem" (e.g. Stanford GSB framing)

That work **diagnoses** the problem: high-stakes decisions (credit, medicine,
strategy) are rejected by leadership when the "why/how" is missing.

- **Typical "explainable AI":** explains a black box's output *after the fact* —
  feature importance, attention maps, a generated rationale. It rationalizes an
  opaque result.
- **Us:** the explanation is not pinned on afterward — the **investigation itself
  is the structure** (evidence → verdict → conclusion), recorded as it is
  produced, not reconstructed. We reduce the box rather than narrate it.

### 2. "Calculator with weights" → business-level transparency

The push is to raise transparency to a level a non-technical executive
understands.

- **Them:** transparency = showing the scoring math ("these weights sum to 80%").
- **Us:** transparency is at the **source level** — here is the actual 10-K, the
  verdict, *why it was rejected*, and what changes if you contest it. The
  aggregation formula is a commodity line item, not the explanation. You reason
  about documents, not about coefficients.

### 3. Decision Intelligence (causal insight + decision metadata for audit)

DI practitioners argue dashboards lose to systems that preserve decision metadata
for later human audit.

- **Where we agree:** we operationalize this literally — an immutable
  `Investigation`, an `ExecutionRecord` (tokens / cost / duration,
  [ADR-010](ADR/ADR-010-investigation-execution-record.md)), and a recorded
  `ChallengeResolution` ([ADR-011](ADR/ADR-011-challenge-taxonomy.md)).
- **Honest caveat:** we do **not** do causal inference (statistical causality).
  Our "causality" is **evidence → conclusion traceability**, not causal models.
  We will not overclaim this.

### 4. Agentic AI whose confidence "adapts to user feedback"

This is the sharpest contrast, and it is exactly [ADR-011](ADR/ADR-011-challenge-taxonomy.md).

- **Them:** the confidence score **adapts to please the user** — feedback moves
  the number. This is confirmation-bias-as-a-service: the user can nudge the
  system toward a desired answer.
- **Us:** feedback is **evaluated reasoning input**. The system rules on it
  *independently* (accept / partially accept / reject), records the reason, and
  the original is **never overwritten** (a new branch; [ADR-004](ADR/ADR-004-immutable-investigations.md),
  [ADR-005](ADR/ADR-005-investigation-branching.md)). **The user can argue — but
  cannot force.**

### 5. The RAG evaluation / observability landscape (2026)

People will also compare us to the RAG tooling ecosystem. The honest map — each
row solves a real problem one layer away from ours:

| Direction | Who / what | What they solve | What's missing (our layer) |
|---|---|---|---|
| Citation evaluation | ALCE-style benchmarks | Do answers carry citations; are they correct/complete | A citation near an answer ≠ support for a specific claim; reported ~50% incomplete citation support even for strong models |
| RAG evaluation | RAGAS, RAGChecker, TruLens, DeepEval | Relevance, faithfulness, groundedness scores; RAGChecker separates retrieval vs generation failures | Scores are for the developer — not a human-readable "why trust this conclusion" |
| Tracing / observability | Langfuse, Arize Phoenix, LangSmith-class | Full request lifecycle: prompt, retrieval, tool calls, latency | Trace shows *what happened*, not *what claim is proven by what evidence* |
| Enterprise evaluators | Microsoft Foundry (groundedness / relevance / completeness) | Per-run model-judged quality scores (1–5) | Single-run checks; no stability of the decision under equivalent phrasings |
| Cross-query consistency research | CQC-RAG and related 2025–2026 work (*unverified preprint — verify before citing externally*) | Runtime answer selection: fix one document pool, re-rank per paraphrase, pick the answer whose evidence support survives all phrasings | Pool is fixed by design — cannot detect that retrieval *missed* the right document entirely; "confidence" is a judge-model score, not an auditable function |

**Where we sit:** one layer below the runtime tricks and one layer above the
dashboards — a **Decision Reliability Layer**. We measure whether evidence,
claims, and confidence *survive equivalent rephrasings of the question*, and
attribute instability to its layer (retrieval vs evidence vs confidence model).
Our live corpus-controlled result is the concrete example: on a well-supported
question embeddings collapsed confidence spread 0.42 → 0.00; on a thin corpus
they honestly did *not* manufacture stability, and the v3 single-source cap
bounded confidence on both retrievers. No tool in the table produces that
statement.

**Validation, not threat:** CQC-RAG's core bet (answers whose evidence support
is stable across paraphrases are more trustworthy) is independently the same
bet as ADR-016 — made at the runtime-selection layer, while we make it at the
QA/regression layer. The two compose; neither replaces the other.

**Known gap we share with the field:** claim-level decomposition
(supported / contradicted / insufficient *per claim*, not per source). TruLens
and groundedness evaluators do this per-answer with an opaque judge; nobody
ships it as an auditable, versioned function. That is the highest-value next
increment for us (tracked for Phase 6).

**Positioning line for the market:** not "explainable RAG" (crowded, weak) but
**"evidence-backed decision reliability for high-stakes use"** — a verifiable
report on *why this answer can or cannot be trusted*, aimed at domains with a
price of error (medical, financial, legal, policy), where AI Act / NIST-style
audit, robustness, and human oversight are requirements, not features.

## One line

All four approaches optimize for making a conclusion **more convincing**. We
optimize for making a conclusion **contestable and immutably auditable**. Their
systems bend toward the human; ours gives the human a cross-examination, then
holds its position and keeps the record.

---

## Deep-dive: CQC-RAG, done critically (2026-07-04)

CQC-RAG is a real research preprint (2026-06-11): paraphrase one question,
build several contexts via reranking the *same* document pool, and pick the
answer whose evidence support is stable across the paraphrases. Validated on
four public QA benchmarks (EM/F1), with baselines, ablations, and 5-seed
reruns on the main comparisons.

| Area | CQC-RAG | Us | Honest read |
|---|---|---|---|
| Core task | Pick the better answer among candidates | Decide if a conclusion deserves trust, show why, persist + replay the run | Ours is a broader product goal |
| Cross-query stability | The paper's central algorithm | Already present: paraphrase variance, retrieval churn, regression lab | Not a unique idea to us — CQC independently validates the direction is real |
| Retrieval | One shared pool, only reranking varies per paraphrase | We *observed* paraphrases actually changing retrieval; switching to embeddings fixed a concrete failure | We stress-test a more painful practical failure (retrieval instability itself), not just re-ranking within a fixed pool |
| Evidence | Answer–evidence pair + yes/no logit judge | Evidence with source, contradiction, duplicate-source clustering, authority, verdict polarity, full replay | We are stronger on auditability/explainability |
| Evaluation rigor | 4 public benchmarks, EM/F1, baselines, 5 seeds | Small synthetic corpus, one domain, hand-authored gold set | **CQC is meaningfully ahead here** — this is the sharpest, most honest gap |
| Productization | Research code (inference/eval scripts), no investigation/audit product | ADRs, versioned confidence model, frozen corpus, replay, regression gate, `Investigation` domain model | We are stronger on engineering/product maturity |

### What we cannot honestly claim (yet)

- "Our confidence score *is* a calibrated probability of correctness." It
  isn't — it's a decision-confidence score, not something validated against
  error rate / coverage / calibration error on a large independent sample.
- "Our approach beats plain RAG across a broad task distribution." We have
  one small synthetic corpus, not a benchmark suite.
- "Authority weighting and duplicate-clustering provably improve quality in
  general." They fix concrete, demonstrated failures in our corpus — that is
  evidence they fixed *those* failures, not a generalization claim.
- "The system is domain-general." It has been validated on the synthetic
  Meridian corpus and, separately, on a real COVID corpus — encouraging, not
  proof of generalization.

### What we can honestly claim

- We caught our own defect mechanically: a polarity bug where confidence was
  scored against the positive hypothesis instead of the actual (possibly
  negative) verdict — found via the regression lab, not by manual review.
- We did not hide retrieval instability — we measured it directly:
  lexical retrieval had visible variance across paraphrases on a
  well-supported question; switching to embeddings collapsed that spread
  (0.42 → 0.00), *and* on a thin corpus the system correctly did not
  manufacture false stability.
- We have replayable runs, a frozen gold corpus, versioned ADRs, a versioned
  confidence model, and regression cases for negation, false premise,
  version conflict, and single-voice/duplicate evidence — closed with
  measured dev/holdout results (see `backend/tests/eval/synthetic/README.md`).

### Positioning line (tested against "would this sound like a hobby project?")

Weak framing (avoid): *"I invented cross-query consistency for RAG."* CQC-RAG
already formalizes and validates this on public benchmarks — claiming it as
original after that reads as unaware of the literature.

Honest, still-strong framing: *"I'm building a reliability/auditability layer
on top of RAG. While building it I found that confidence breaks not just from
reasoning errors but from retrieval instability under paraphrasing. I built
reproducible regression cases so the system can catch that class of failure
mechanically, instead of just rendering nice-looking citations. CQC-RAG is
recent independent validation that cross-query consistency is a real signal —
but my goal isn't just picking the best candidate answer, it's a verifiable
decision trail: evidence, contradictions, source dependence, replay, and the
reasons behind a verdict."*

### Where this is useful to an existing 6-month-old decision-product team

The likely gap in a 2-person, 6-month effort on a corporate decision product
is not the demo — it's the boring, hard-to-fake parts:

1. **Regression/evaluation layer** — does the same-meaning question keep
   producing a stable verdict after a prompt/model/retrieval change?
2. **Decision replay + audit trail** — exact reproducibility of a past
   verdict (question, model/prompt version, documents, chunks, evidence).
3. **Evidence quality** — single-source illusion, duplicate/syndicated
   sources, contradictions, stale documents, weak-authority sources.
4. **Enterprise backend maturity** — turning a decision concept into a real
   aggregate/API/versioning/observability system, not just a chat UI over an
   LLM call.

Approach it as *"does your evaluation/replay layer already exist, or is this
still open?"* — not as *"I built your product already."* If they already have
it, the useful follow-up is *"what's the most painful unsolved technical
piece right now?"* The value on offer is turning a fuzzy trust problem into
architecture, tests, and working code — not a novel idea nobody has had.
