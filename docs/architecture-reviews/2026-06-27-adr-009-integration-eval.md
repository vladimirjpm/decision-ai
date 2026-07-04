# Independent Architecture Review — ADR-009 (Integration & Evaluation Against Reality)

**Date:** 2026-06-27
**Reviewer:** Independent cold-pass review (architect agent, no prior conversation context — read the code and docs directly).
**Subject:** ADR-009 proposal (connect DecisionAI to an external system to test decisions, run on real data, be consumed as a service).
**Why this is kept:** Cold, code-grounded reviews are valuable to re-read months later — they record which design choices were deliberate and why, and what risks were known at the time.

> Outcome: the review was accepted; ADR-009 was rewritten to incorporate its
> corrections. See [ADR-009](../ADR/ADR-009-integration-and-evaluation-against-reality.md).

---

## Architecture Review: ADR-009 (Integration & Evaluation Against Reality)

I read the docs, all the cited ADRs, and the actual backend (domain, application, infrastructure, benchmark, routes). ADR-009 is directionally correct and admirably restrained ("design only, fixes direction, no rewrite"). But it leans on several seams that **do not exist yet or are shaped differently than the ADR implies**, and it under-specifies the one thing that is actually the product's whole thesis: calibration. Below is the sharpened version.

## 1. Does ADR-009 match the actual code seams?

**What's genuinely true (the ADR's foundation is real):**
- The `ReasoningEngine` port (`ports.py:32`) is real, clean, and the `LlmReasoningEngine` stub (`reasoning/llm.py`) already establishes the swap-in seam. ADR-009 saying "EvidenceProvider mirrors ReasoningEngine" is a fair pattern claim.
- Immutability is real and enforced structurally, not just by convention: `branch()` raises if not completed, completed aggregates are insert-only (`repository.py:26` — "no update path by design"), `record_reasoning`/`complete` reject re-completion. ADR-009's reproducibility/audit claim (Negative trade-off notwithstanding) rests on solid code.
- Evidence-by-reference (ADR-003) is real: `EvidenceSourceModel` is a shared catalog, `EvidenceModel` snapshots title/excerpt per investigation (`models.py:83`), so provenance survives source mutation. ADR-009's "evidence enters via the aggregate, by reference" is accurate.
- The benchmark is genuinely engine-agnostic via DI (`runner.py:35` injects the engine, in-memory repo). ADR-009's "extend the benchmark" is plausible because the harness is already shaped to take a different engine.

**Mismatches between ADR-009 and reality — call these out:**

1. **ADR-008's analyzer pipeline does not exist.** ADR-009 says "analyzers (ADR-008) can host a data-correctness or outcome agent" as if the pipeline is a seam it can plug into. It is not built — `_finalize` (`use_cases.py:16`) calls `assess_confidence` inline. There is no `Analyzer` port, no `application/pipeline.py`, no `domain/analysis/`. So ADR-009 is **stacking a proposed feature on a proposed feature**. An "outcome agent as analyzer" is two unbuilt layers deep. This dependency should be made explicit, or severed.

2. **`Outcome` has no home in the current model, and the ADR is ambivalent about where it lives.** This is the central unresolved question (see §2).

3. **`external_ref` "on Investigation/Case" — there is no Case.** The Roadmap explicitly says "Case = root investigation (no Case aggregate, no migration)" (Roadmap.md:67). ADR-009 repeatedly says "Investigation/Case" as if Case exists. It doesn't. `external_ref` would land on `Investigation` only, and that has aggregate-identity implications (see §6).

4. **The benchmark cannot express calibration today, structurally — not just "needs more data."** The scoring model is **pass/fail set-equality with a hand-authored confidence *range*** (`scoring.py:69`, `scenarios.json` `confidence_min/max`). That is a regression guardrail against the deterministic engine, *not* a calibration harness. There is no notion of a binary outcome, no Brier computation, no binning/reliability. ADR-009 treats "extend the benchmark" as additive; it's actually a **second, differently-shaped harness** (see §3).

5. **`confidence_model_version` is referenced by ConfidenceModel.md but not persisted.** `ConclusionModel` (`models.py:106`) stores `confidence` and `breakdown` but **no model version**. ADR-009's whole backtest premise — "score *this* confidence model against reality" — is meaningless without knowing which model produced a given score. This is a concrete, cheap gap that ADR-009 should have flagged and didn't (see §6).

## 2. Where ADR-009 is wrong / risky / mis-scoped

**`Outcome` should NOT be a domain concept on the Investigation aggregate. It belongs in the evaluation layer.** The ADR waffles ("links an Investigation *or a benchmark case*") and lists "where it should live" as an open trade-off. Resolve it firmly: **Outcome is eval-only.**

Reasons grounded in this codebase:
- An Outcome arrives *after* completion ("delayed truth"). Putting it on the immutable aggregate either violates ADR-004 (you'd mutate a completed Investigation to attach the outcome) or forces an awkward append-only side-table that pretends not to be a mutation. The cleaner model: Outcome lives in a separate store keyed by `investigation.id` + `external_ref`, owned by the benchmark/eval bounded context, never touching the aggregate.
- The domain's invariant is "conclusion traceable to evidence." "Was the decision right?" is a *judgment about* the investigation, not part of it. That is exactly the "read the investigation, emit findings" shape ADR-008 describes — but as the ADR itself notes, the cross-time monitor "has a different lifecycle (a scheduled job)... not a per-investigation pipeline step." **Outcome reconciliation is that scheduled job, not an analyzer.** ADR-009 contradicts ADR-008 here by implying outcome scoring is an analyzer.

So: `external_ref` on the aggregate (a passive correlation handle, fine, immutable at creation) **yes**; `Outcome` as a domain entity **no** — it's an eval-side table joined by `external_ref`/`id`.

**`EvidenceProvider` — right seam, but the ADR mis-frames the boundary.** ADR-009 says "A real reasoning engine = LLM + EvidenceProvider" and also "evidence still enters through the engine." Those are in tension. Pick one:
- If the engine *uses* the provider internally (retrieval is part of reasoning), then `EvidenceProvider` is an **infrastructure collaborator of the LLM engine**, not an application port the use-case wires. The use-case stays `(repo, engine)`; the engine is constructed with a provider. This is the right call — retrieval strategy (RAG, vector, SQL) is reasoning-specific and should be swappable *with* the engine, not orthogonally.
- ADR-009 instead implies a top-level application port parallel to ReasoningEngine, which would push retrieval orchestration into the use-case and couple the application layer to "candidate sources" plumbing it currently knows nothing about (`use_cases.py` is 64 lines and pristine).

**Recommendation:** make `EvidenceProvider` a port *consumed by the LLM engine in infrastructure*, not a new application port. The aggregate boundary is already protected because evidence only enters via `ReasoningResult` → `record_reasoning`. This is under-engineered in the ADR (it adds a port that doesn't need to be at that layer).

**Async API + MCP server are over-scoped for "test the decisions."** ADR-009 bundles three concerns and admits they're separable, then proposes building all three. For the stated goal ("test the decisions it makes"), the async API and MCP server are **irrelevant** and add auth/rate-limit/idempotency operational surface (the ADR's own "Negative"). They belong in a *separate* ADR for the "consumed as a service" concern. Bundling them dilutes the one valuable thing.

## 3. Is the benchmark shaped to support calibration? (No — concretely what's missing)

The current harness measures **"does the deterministic engine still produce the scripted verdicts and a confidence in a hand-picked range."** Calibration measures **"across many decisions with binary realized outcomes, does predicted confidence p match observed frequency of being right."** These need different data and different math:

What's missing, concretely:
- **A binary (or graded) realized outcome per case.** `scenarios.json` has no `outcome` field — only `expect.confidence_min/max`. Calibration needs `outcome: correct|incorrect` (the ground truth of reality), distinct from `expect` (what we assert the engine should do).
- **Outcome scoring code.** `scoring.py` has no Brier (`mean((p - o)^2)`) and no reliability binning. `ScenarioResult` carries `confidence: float | None` and pass/fail — the raw material for Brier is *almost* there (you have `p`), but there's nowhere for `o`.
- **Volume + spread.** Calibration over 5 scenarios at essentially 5 distinct confidence values is statistically vacuous. Reliability diagrams need tens-to-hundreds of decisions spread across the [0,1] range. This is a dataset problem the ADR hand-waves as "grows later."
- **Separation of two report types.** `report.py` produces a pass/fail table + regression diff. A calibration report (reliability curve, Brier, ECE) is a new artifact, not a column. Trying to overload the existing `ScenarioResult`/`diff_baseline` flow will entangle "regression safety" with "calibration measurement" — keep them as two harnesses sharing the runner.

**The good news:** `runner.py` is the reusable spine. `run_all(engine)` returning per-scenario `(confidence, ...)` is exactly what a calibration pass needs; you add an outcome join and a new scorer alongside `score()`. No restructuring of the runner — additive scorer + dataset field + new report.

## 4. Determinism / reproducibility once a real LLM lands

ADR-009 mentions `temperature=0` + caching in one line. That's insufficient and slightly naive. What actually breaks backtests:

- **`temperature=0` is not deterministic** across most hosted LLMs (MoE routing, batching nondeterminism, server-side model updates). You cannot reproduce a score six months later by re-running. The real reproducibility mechanism the codebase *already has* is **immutability**: the `ReasoningResult` (evidence verdicts, relevances, conclusion) is persisted in the aggregate. Backtests should **replay the stored aggregate through the (versioned, deterministic) confidence model**, not re-invoke the LLM. The confidence model (`confidence_model.py`) is already pure — *that's* your deterministic, reproducible scorer. ADR-009 misses that the determinism it needs already exists in the domain; the LLM never needs to be deterministic for *confidence* backtests.
- **Pin the model id + prompt + retrieval set in the record.** For "re-derive the decision" reproducibility (vs "re-score confidence"), you need to persist: model id (e.g. `claude-opus-4-8`, per the llm.py hint), prompt/version, and the exact candidate `source_id` set returned by `EvidenceProvider`. None of these have columns today.
- **Cache keyed by (model, prompt, source-set)** for cost, not correctness. Frame it as cost/replay convenience, not the determinism guarantee.

Net: the determinism story should be reframed — *confidence* is deterministically reproducible via the pure model + immutable evidence; *reasoning* is not, so you snapshot it. ADR-009 conflates the two.

## 5. Highest-leverage first thing to build — and the smallest honest MVP

**Build the calibration loop against the existing deterministic engine, end to end, before any LLM or API.** The product's entire differentiator is "trustworthy confidence." You can prove the *machinery* of calibration works today, with zero LLM risk, because you already have a deterministic engine producing real confidence scores.

**Smallest honest MVP (one vertical slice, all in `backend/benchmark/`, no domain/API changes):**
1. Add an `outcome` field (`correct`/`incorrect`, nullable for "not yet known") to `scenarios.json`. Hand-label the 5 existing scenarios as a start; this is the "human-in-the-loop" mode in its cheapest form.
2. Add `calibration.py` next to `scoring.py`: compute Brier score and a coarse reliability table (e.g. 5 bins) from the `(confidence, outcome)` pairs `run_all` already produces.
3. Add a calibration section to the report.
4. Expand the dataset enough to be non-trivial (aim for ~30+ labeled cases across the confidence range — needs more questions/sources, which the Roadmap already wants).

This MVP: touches no domain code, no migration, no aggregate boundary, no auth. It turns "80% confident" into a measured (if small) Brier number *today*, and the exact same harness later measures the LLM engine — delivering the ADR's headline claim with the least risk. Everything else in ADR-009 (`EvidenceProvider`, async API, MCP) is downstream of proving this loop works.

Persist `confidence_model_version` (§6) as the one tiny domain/DB change that should ride along, so calibration numbers are attributable.

## 6. Architectural landmines ADR-009 hasn't accounted for

- **`confidence_model_version` not persisted** (`models.py:106`). Without it, backtesting/calibration cannot attribute a Brier score to a model version, and v1→v2 comparison (promised in ConfidenceModel.md) is impossible to do honestly. **Cheapest, highest-value fix; do it now.** Requires an Alembic migration + a field on `Conclusion`.
- **Aggregate identity vs `external_ref`.** Putting `external_ref` on Investigation is fine *only if set at creation and immutable*. But the natural workflow is "decision made now, external system's record id known now, *outcome* known later." If `external_ref` is the join key and it must be set at creation, the create path (`CreateInvestigation.execute`, which currently takes only a question) needs to thread it through — currently the route hardcodes `DEMO_QUESTION` with no external context. Don't let `external_ref` become a post-hoc mutation of a completed aggregate (ADR-004 violation). Resolve: it's an input to `start()`, immutable thereafter.
- **Multi-tenancy / auth is entirely absent and the ADR treats it as an API add-on.** There is **no tenant/owner column anywhere** — `InvestigationModel` has no `tenant_id`/`owner_id`. The moment DecisionAI consumes real evidence from a real system "as a service," investigations and the shared `evidence_sources` catalog become cross-tenant data. The shared-catalog design (ADR-003) is great for dedup but is a **tenant-isolation hazard**: one tenant's source ids/excerpts in a global table. This needs a deliberate decision (shared vs per-tenant catalog) *before* real ingestion, not bolted on with "auth" in the API bullet.
- **`EvidenceProvider` + evidence provenance (ADR-003).** When a provider returns candidates, the `EvidenceRef` snapshot (title/excerpt) must capture provider response *at evaluation time* for reproducibility — and ideally a content hash / retrieved-at timestamp. Today `EvidenceRef` has no `retrieved_at` or source-version hash. For "test against reality" you'll want to know the source state when the decision was made vs now. Add provenance fields when the provider lands.
- **Outcome leakage / lookahead bias in backtests.** Not mentioned at all. A backtest over historical cases must ensure the `EvidenceProvider` only returns evidence that existed *as of the decision date*, or calibration is fraudulent (the engine "knew" the future). This is a first-class requirement for any "backtest" mode and needs an as-of date on the provider query. The confidence v2 "Recency / as-of date" note (ConfidenceModel.md) hints at this but ADR-009 doesn't connect it.

## Summary: what's right / change / missing

**Right:** reuse-existing-seams instinct; immutability as the audit/reproducibility foundation (real in code); calibration as the headline metric (correct thesis); engine-agnostic benchmark spine; "design only" restraint.

**Change:**
- Make `Outcome` **eval-only**, not a domain entity; reconcile via scheduled job, not analyzer (ADR-009 contradicts ADR-008 here).
- Make `EvidenceProvider` a port **consumed by the LLM engine in infrastructure**, not a new application port.
- **Unbundle** the async API + MCP into a separate "consumed as a service" ADR; they don't serve "test the decisions."
- Reframe determinism: confidence is reproducible via the **pure model + immutable evidence**, not via LLM `temperature=0`.
- Stop saying "Investigation/Case" — there is no Case (Roadmap.md:67).

**Missing:**
- `confidence_model_version` persistence (`models.py`) — blocks the entire backtest premise.
- A real calibration scorer (Brier/reliability) — current `scoring.py` is pass/fail set-equality + confidence *range*, not calibration.
- An `outcome` (ground-truth) field in the dataset distinct from `expect`.
- As-of-date / lookahead-bias guard for backtests.
- Tenant isolation decision for investigations and the shared evidence catalog.
- Provenance fields (`retrieved_at`, source hash) on `EvidenceRef` for the provider path.

**Recommended first MVP cut:** the calibration loop in `backend/benchmark/` over the existing deterministic engine — add `outcome` to `scenarios.json`, a `calibration.py` (Brier + reliability bins) beside `scoring.py`, a report section, ~30 labeled cases, and persist `confidence_model_version`. No LLM, no API, no migration beyond the version column. Prove the trust mechanism works on the engine you already have; everything else in ADR-009 is downstream of that.
