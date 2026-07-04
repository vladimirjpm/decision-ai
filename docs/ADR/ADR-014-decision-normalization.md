# ADR-014: Decision Normalization — Structured Spec Before Investigation

**Date:** 2026-06-29
**Status:** Proposed

---

## Context

LLM-агенты недетерминированы. Один и тот же смысловой вопрос, заданный разными
словами, может привести к разным результатам: к разным гипотезам, разному набору
доказательств и к разному вердикту. Это подрывает доверие — пользователь видит,
что одно и то же бизнес-решение получает разные ответы.

Проблема усиливается тем, что два вопроса могут быть **лексически похожими, но
семантически разными**:

> «Стоит ли открыть дочернюю компанию в Германии?»
> → стратегия выхода на рынок; criteria: revenue, sales cycle, competition

> «Нужно ли открыть дочернюю компанию в Германии, чтобы нанять 30 сотрудников
>  до конца квартала?»
> → вопрос найма и трудового права; criteria: hiring timeline, labour law, cost

Embedding-близость этих вопросов может быть ≥ 90%, но нужные доказательства и
критерии — разные. Поэтому semantic similarity — лишь подсказка («на что похоже»),
но не ответ («что именно мы решаем»).

Решение: **Decision Normalization** — отдельный шаг перед расследованием,
превращающий свободный текст в подтверждённый пользователем `DecisionSpec`.

## Guiding principle

> **Свободный вопрос — это отправная точка, а не предмет расследования.
> Расследование начинается с подтверждённого Decision Spec.**

## Decision

### 1. Новый порт `DecisionNormalizer`

Зеркало `ReasoningEngine`: сначала `ScriptedDecisionNormalizer` (как `ScriptedReasoningEngine`),
потом LLM-реализация за тем же интерфейсом. Ноль изменений в домене при свопе.

### 2. `DecisionType` — закрытый enum, не свободная строка

Варианты: `market_entry`, `legal_entity_setup`, `build_vs_buy`, `vendor_selection`,
`pricing_change`, `hiring_plan`, `other`. LLM классифицирует *в* него, а не
генерирует текст. Расширяется через ADR.

### 3. Differences-gate — обязательный шаг

Если `businessGoal` не выводится из текста однозначно — нормализатор **не
предлагает spec**, а задаёт уточняющий вопрос: «Какая главная цель — продажи,
найм или compliance?». Это ядро механизма: убирает разброс там, где лексика
совпадает, а смысл расходится.

### 4. Provenance на каждом поле

Каждое поле spec помечается источником:

- `user_stated` — грандировано в тексте пользователя
- `ai_suggested` — предложено нормализатором
- `template` — взято из шаблона по DecisionType (детерминированно)
- `user_added` — добавлено пользователем при редактировании

`ai_suggested` поля рендерятся отдельно и removable по умолчанию.
Нормализатор не должен фабриковать constraint без явного основания в тексте.

### 5. Required dimensions — детерминированы по типу

В MVP dimensions для каждого `DecisionType` задаются статическим dict (без LLM).
Это бесплатный детерминированный выигрыш и демонстрация «fixed template by type».

### 6. Vector search — отложен на пост-MVP

В MVP шаблоны захардкожены по типу. Vector search добавляется позже как
*retrieval кандидата* («на что похоже»), но решение о типе и spec принимается
через differences-gate и подтверждение, не через similarity score.

### 7. Проекция в существующий пайплайн

Подтверждённый `DecisionSpec` проецируется в `InvestigationQuestion` (с полями
`text`, `assumptions`, `constraints`). Весь остальной пайплайн не меняется.

### 8. `NormalizationRun` — immutable, write-once

Как `ExecutionRecord` (ADR-010): отдельный store, не часть агрегата. Хранит
`rawInput`, `proposedSpec`, `engineVersion`, `usage`. `UserConfirmation` хранит
`confirmedSpec` + `editedFields` (сигнал качества нормализатора).

### 9. `canonicalKey`

`hash(decisionType + canonical(decision) + sorted(criteria))` — ключ идентичности.
На нём строятся: дедупликация похожих расследований, группировка в UI
(«Same decision type: 3 investigations»), diff в benchmark.

## Что не делать в MVP

- Универсальный шаблонный движок
- ML-классификатор типов
- Авто-извлечение чисел из constraints
- Merge веток по canonicalKey
- Vector similarity как основа для определения типа

## UX

**До запуска:** карточка «Вот как я понял ваше решение»:
- «Из вашего текста» — `user_stated` поля с подсветкой
- «Предлагаю уточнить» — `ai_suggested` + template, removable
- Differences-gate: если цель неоднозначна — вопрос раньше spec

**После подтверждения (хедер расследования):**
- `You asked:` — исходный free-text (provenance)
- DecisionSpec-чип: тип + ключевые constraints, collapsible — источник истины

**Группировка по canonicalKey:** бейдж «Market Entry · 3 investigations»,
действие Compare → переиспользует существующую diff/branch-механику.

## Тестирование устойчивости (расширение Phase-2 harness)

- **Paraphrase-clusters:** N перефразирований на каждый canonical spec
- **Type consistency rate:** % кластеров, где все перефразирования → один `DecisionType`
- **Grounding precision:** доля `user_stated` полей, реально присутствующих во входе; цель ≈ 1.0
- **Edit rate** (прод): сигнал качества нормализатора
- **Baseline-сравнение:** разброс вердиктов без нормализации vs с ней

## Три понятия, которые не надо путать

- **Reproducibility** — свойство *записи*; уже реализовано (telemetry, ExecutionRecord)
- **Consistency** — нормализация делает разброс при похожих входах *меньше*, вероятностно, измеримо
- **True determinism** — LLM не гарантирует; нормализация сжимает входное пространство, чтобы детерминированное ядро чаще видело стабильный вход

## Consequences

**Positive:**
- Разброс из-за перефразирований снижается: LLM-нормализатор — меньшая,
  жёстче ограниченная задача, чем open-ended расследование
- Предмет расследования зафиксирован до запуска и подписан пользователем
- Canonicalization даёт дедупликацию и группировку расследований
- Провенанс на полях защищает от галлюцинированных constraints

**Negative / trade-offs:**
- Нормализация — тоже LLM-вызов: высокий similarity ≠ одинаковый spec
- Confirmation fatigue: если spec почти всегда верный, пользователи штампуют
  Confirm — добавить дешёвое inline-редактирование, различать `user_stated` / `ai_suggested` визуально
- Differences-gate блокирует быстрый запуск: escape hatch — `additionalContext`
  (свободное поле, идёт в расследование без нормализации)

## Related

- [ADR-005](ADR-005-investigation-branching.md) — branching после нормализации не меняется
- [ADR-006](ADR-006-explainability-first.md) — spec и provenance — часть explainability
- [ADR-010](ADR-010-investigation-execution-record.md) — NormalizationRun = тот же паттерн что ExecutionRecord
- [ADR-011](ADR-011-challenge-taxonomy.md) — challenge как evaluated input; нормализация того же духа на входе
- [OpenQuestions.md](../OpenQuestions.md) — insufficient-data signal
- [Roadmap.md](../Roadmap.md) — Phase 4.5 (перед Phase 5 LLM reasoning)
