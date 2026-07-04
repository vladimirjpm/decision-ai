# ADR-015: Decision Trace View (reserved)

**Date:** 2026-06-29
**Status:** Reserved — not yet designed, строить после Phase 4 + ADR-014

---

## Идея

Организующий принцип Investigation Workspace: линейная история расследования
в порядке исполнения.

```
Decision Setup        ← ADR-014: как поняли вопрос (DecisionSpec)
→ Evidence Evaluation ← что собрали и как оценили
→ Confidence          ← как посчитали verdict (breakdown)
→ Branching           ← что изменилось после challenge (Decision Diff)
```

## Ключевые решения (зарезервированы)

1. **Не отдельная вкладка.** Workspace *и есть* trace, если разложить его
   вертикально по порядку исполнения. Trace = компоновка, не новый набор панелей.

2. **Эпистемический ≠ операционный.** Два разных среза одного run:
   - **Операционный trace** — timing, tokens, cost, span tree (ADR-010, уже есть)
   - **Эпистемический trace** — «как рассуждали»: setup → evidence → confidence → branch (этот ADR)
   Не сливать в одно слово и не в одну панель.

3. **Строить последним.** Рамка бессмысленна, пока нет контента всех стадий:
   - Decision Setup: ADR-014 (Phase 4.5, не построено)
   - Investigation Tree UI: Phase 4 (не построено)
   - Только после них Trace собирает реальные данные, а не пустые слоты.

## Related

- [ADR-010](ADR-010-investigation-execution-record.md) — операционный trace (span tree)
- [ADR-014](ADR-014-decision-normalization.md) — Decision Setup, первая стадия trace
- [Roadmap.md](../Roadmap.md) — Phase 4 (tree UI), Phase 4.5 (normalization)
