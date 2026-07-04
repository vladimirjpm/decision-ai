# Open Questions

The current architecture represents the initial version of the Decision Intelligence Platform.

The following architectural questions remain intentionally open and will be revisited as the platform evolves.

---

## Domain Model

- Should Evidence be reusable across multiple Investigations?
- Should Hypotheses be investigation-specific or reusable domain objects?
- Should Conclusions be immutable after creation?
- Does an Investigation require explicit states (Draft, Running, Completed, Challenged, Archived)?

---

## Investigation Process

- Should Investigation Steps become first-class domain entities?
- How should confidence evolve throughout an investigation?
- Should validation be represented as a separate domain concept?

---

## Decision Intelligence

- How should conflicting evidence affect the final conclusion?
- ~~How should confidence be calculated and explained?~~ → **Proposed direction**
  (see [ADR-007](ADR/ADR-007-confidence-model-v2.md), [ConfidenceModel.md](ConfidenceModel.md)):
  a versioned, weighted set of explainable factors. v1 (single deterministic
  formula) is in use; v2 (six-factor model) is the fixed direction, not yet built.
  Remaining sub-questions: factor weights, single-source diversity cap, whether
  Recency matters in the first domain.
- Should multiple conclusions coexist within a single Investigation?
- **Insufficient-data signal:** когда данных недостаточно для точного ответа — как это сигнализировать?
  Два разных случая: (1) LLM не нашёл ни одного источника → уже блокируется `ConclusionWithoutEvidence`;
  (2) источники есть, но confidence остаётся близко к 0.50 (нейтральный prior) → системе нечего
  сказать сверх "нет данных", но она молча возвращает score без предупреждения.
  Возможные решения: порог-предупреждение (например `confidence < 0.55` при `evidence_final < 2`),
  явное поле `data_quality_warning` в `ConclusionOut`, или отдельный вердикт `"undecided"`.
  Нужно решить: где граница (domain vs. API vs. UI), как назвать, и сохранять ли в БД.
- **Confidence: single-document over-counting** и **WEAK_PENALTY-перегиб** (замечены на живом
  прогоне Phase 5, 2026-07-01) → **направление зафиксировано в
  [ADR-018](ADR/ADR-018-confidence-model-v3.md), status Proposed.** Кратко: (1) N чанков из
  одной статьи считаются как N независимых подтверждений → раздувает до 0.99; (2) `WEAK_PENALTY`
  −0.2 применён не к тому случаю — он проектировался под user-override (ADR-011), а срабатывает
  на нормальный среднерелевантный accept от LLM, активно снижая уверенность (вопрос №4: 0.99→0.55).
  v3-направление: монотонный малый плюс за accepted, минус только за contradicting, diminishing
  returns + grouping по `document_id`. **Реализация — только после серии live-прогонов**; v2
  остаётся неизменным для старых runs.

---

## Branching

- How should Investigation Branches inherit evidence from the original Investigation?
- Can branches merge back into a single Investigation?
- Should branch comparison become a core platform capability?

---

## Evidence

- How should duplicate evidence be detected?
- How should evidence freshness affect investigations?
- Should evidence reliability be manually assigned or automatically estimated?

---

## Platform

- Should the platform expose an API, SDK or MCP interface?
- Can Decision Intelligence be integrated into existing AI assistants without modifying them?
- Which platform components should be reusable across different business domains?

---

## Future Research

Potential future domains include:

- Enterprise Knowledge Search
- Bug Investigation
- Incident Analysis
- Security Operations
- Compliance Auditing
- Legal Document Analysis
- Scientific Research
- Financial Due Diligence
