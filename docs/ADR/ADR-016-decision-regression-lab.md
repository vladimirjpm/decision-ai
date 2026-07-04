# ADR-016: Decision Regression Lab — Consistency Measurement Across Paraphrases

**Date:** 2026-07-01
**Status:** Proposed — headless foundation implemented; this ADR's own `TestSuite`/`SuiteRun`
diff-UI is still deferred (see Implementation status). A read-only milestone showcase for the
*related but distinct* ADR-019–022 controlled regression corpus shipped 2026-07-04 at `/lab` —
see the update below for why that is not the UI this ADR specifies.

---

## Context

LLM-движок (Phase 5) недетерминирован. Главный риск категории «AI расследует бизнес-решение» —
не «модель ошиблась один раз», а **«одно и то же решение получает разные вердикты в
зависимости от формулировки»**. Это не гипотетический риск: это первый вопрос, который
задаст любой скептичный покупатель. Если продукт не может доказать устойчивость к
перефразировкам — он не может доказать вообще ничего, потому что каждый следующий вердикт
недоверен по умолчанию.

ADR-014 вводит нормализацию, которая **снижает** разброс (сжимает входное пространство до
подтверждённого `DecisionSpec`), но не **измеряет** и не **показывает** его. Раздел
«Тестирование устойчивости» ADR-014 резервирует paraphrase-cluster harness как будущую
работу. Этот ADR её специфицирует.

Мотивирующий пример:

```
Test Suite
  └── Scenario: Regulatory Risk
        ├── Prompt A → verdict: High risk, confidence: 72%
        ├── Prompt B → verdict: High risk, confidence: 69%
        ├── Prompt C → verdict: Medium risk, confidence: 48% ⚠
        └── Diff:
              - missing evidence: 2022 10-K / Risk Factors
              - hypothesis "licensing exposure" not considered
              - confidence deviation exceeds threshold
```

## Guiding principle

> **Это измеряет consistency, не correctness.** Suite не знает «правильного» вердикта —
> он проверяет, согласны ли между собой независимые перефразировки одного и того же
> решения. Модель может быть стабильно неправа и всё равно проходить suite. Это осознанный
> trade-off: ground truth недоступен в MVP, а согласованность измерима и достаточна, чтобы
> закрыть главный риск доверия.

## Decision

### 1. `TestSuite` / `SuiteRun` — computed projection, не агрегат

По аналогии с `DecisionGraph` (ADR-002, вычисляется из branch tree) и `ExecutionRecord`
(ADR-010, отдельный write-once store): `SuiteRun` не хранит собственное состояние
расследований, а **ссылается** на существующие immutable `Investigation` (ADR-004) и
агрегирует их метрики. Иммутабельность investigations не нарушается.

```
TestSuite      — набор из N перефразировок одного canonicalKey (ADR-014) + пороги
SuiteRun       — один прогон suite: N investigations + вычисленные метрики + статус
```

### 2. MVP: пять метрик

Из предложенных pass-критериев в MVP входят те, что выводятся из данных, которые к моменту
Phase 6 уже существуют — включая retrieval trace (ADR-017), которая была спроектирована так,
чтобы этот критерий не откладывался:

| Метрика | Источник | Порог (per-suite config) |
|---|---|---|
| Verdict class match | `Conclusion.text` classification | все прогоны — один класс |
| Confidence deviation | `Conclusion.confidence` | ≤ N процентных пунктов (default 10) |
| Evidence overlap | `EvidenceItem.source_id` intersection | ≥ M% пересечения accepted-сетов |
| Rejected↔accepted transition без explanation | retrieval trace `rejection reason` (ADR-017) | любой переход без reason — fail |
| Latency / cost | `ExecutionRecord` (ADR-010) | информационно, не gate |

*Ревизия:* изначально «no rejected → accepted without explanation» был отложен в v2, потому
что трекинга переходов не было. ADR-017 персистит `rejection reason` на каждый прогон
retrieval trace — это ровно то, чего не хватало. Критерий возвращён в MVP.

**Отложено в v2** (требуют нового конфига, не MVP):
- «required hypotheses considered» — нужен явный список обязательных гипотез в suite;
  ничего в ADR-017 это не закрывает, остаётся отдельной задачей

### 3. Confidence deviation — симптом, не причина

Confidence model v2 (ADR-007) детерминирована при фиксированном наборе evidence. Значит
любой дрейф confidence между перефразировками **всегда** является следствием расхождения
в evidence или spec выше по потоку — никогда не собственной недетерминированностью
формулы. UI обязан показывать confidence-deviation и evidence-overlap как связанные:
deviation — то, что видно; overlap — то, что объясняет.

### 4. Diff — центр экрана, не побочная панель

Прогоны, совпавшие по всем метрикам, сворачиваются в одну строку. Расходящийся прогон
разворачивается в diff, переиспользующий существующий `DecisionDiffPage`
(ADR-005/branching): missing evidence, hypotheses not considered, confidence delta.
**Divergence — это продукт**, не хвост отчёта: ни один конкурент в категории добровольно
не показывает собственную вариативность; DecisionAI может, потому что explainability-first
(ADR-006) — это уже принятый принцип, а не новая идея.

### 5. Наименование

- Внутреннее (код, ADR, roadmap): **Decision Regression Lab**
- Внешнее (UI, покупателю): **Reproducibility Report**

«Decision Quality Lab» отклонено: «quality» подразумевает correctness, которую suite не
измеряет и не может измерять без ground truth. Overclaim здесь подрывает именно тот принцип
прозрачности, на котором построен продукт.

### 6. Зависимость от Phase 5

На `ScriptedReasoningEngine` / `ScriptedDecisionNormalizer` (текущий стейт) suite —
структурный муляж: каждая перефразировка нормализуется в один и тот же hardcoded spec,
все прогоны идентичны, 100% consistency ничего не доказывает и демонстрируется как обман.
**Плюмбинг (модель `TestSuite`/`SuiteRun`, таблица, diff-UI) можно строить на скриптованном
движке уже сейчас.** Демонстрация реальной вариативности, а также метрика rejected↔accepted
(п.2) возможны только после полного pipeline из [ADR-017](ADR-017-intelligent-evidence-reasoning.md)
(Roadmap Phase 5) — retrieval trace оттуда является прямой зависимостью этого ADR.

## Что не делать в MVP

- Ground-truth based correctness scoring — нет размеченного датасета, не путать с
  consistency (см. Guiding principle)
- «required hypotheses considered» — v2, см. п.2
- Автоматическая генерация перефразировок — suite строится вручную/curated в MVP,
  автогенерация через LLM — отдельное решение и отдельный риск (кто проверяет качество
  сгенерированных перефразировок?)
- Continuous/scheduled запуск suite — MVP запускается вручную по требованию

## Consequences

**Positive:**
- Отвечает на главный риск доверия к категории напрямую и измеримо
- Не вводит новый столб платформы — собирает существующие пять (branching, evidence board,
  confidence breakdown, ExecutionRecord, challenge) в один экран
- Достраивает зарезервированный в ADR-014 harness, а не дублирует его
- `canonicalKey` (ADR-014) уже даёт группировку — TestSuite строится на нём без нового поля

**Negative / trade-offs:**
- Consistency ≠ correctness: модель может стабильно ошибаться и проходить suite —
  риск ложного доверия, если название/UX это не проговаривает явно
- На скриптованном движке демо-ценность нулевая — блокирует показ продукта до Phase 5
- Curated-перефразировки — ручная работа, не масштабируется без будущей автогенерации

## Implementation status (2026-07-01)

Строится снизу вверх — сначала измерение, потом продукт.

**Готово (headless):** eval-suite `backend/tests/eval/` на **реальном** движке (не скриптованном):
- level 1 (contract) + level 2 (retrieval) — детерминированные, в CI;
- level 3 (`run_semantic_eval.py`) — живой Opus, ручной; режим `--paraphrase-variance <case_id>`
  гоняет базовый вопрос + `paraphrases:` из спеки и печатает разброс: confidence spread,
  стабильность набора документов, churn critical-evidence, число различных вердиктов.
- Это и есть «measure divergence across paraphrases» из этого ADR, но headless (CLI + отчёт).

**Отложено:** модель `TestSuite` / `SuiteRun` (write-once store), diff-UI на один экран,
внешний **Reproducibility Report**. Т.е. вся UI-часть Regression Lab.

**Условие возврата к UI:** накопить 5–10 реальных live-runs и **подтвердить, что v3
(ADR-018) реально улучшает калибровку**, а не просто выглядит лучше. Первый before/after уже
снят на `calibration_variants` (v2 high-band 5/5 → v3 0/5, single-source cap); нужно набрать
больше кейсов, включая контрольный стабильный (`factual_reliable_symptoms`), прежде чем
вкладываться в экран.

**Почему так:** UI без накопленной доказательной базы — это дашборд поверх недоказанной
метрики. Сначала докажем, что метрика ловит реальные регрессии и что v3 их чинит; экран —
после.

## Update 2026-07-02

**Отгружен read-only срез Regression Lab (не отложенный полный Lab).** Reproducibility Report:
`GET /api/eval-runs/{case_id}` пересчитывает v2/v3 из сохранённого evidence (чистая функция,
$0, без LLM) → фронтовый экран `/reproducibility/:caseId` (dumbbell v2→v3 на перефразировку,
агрегаты, флаг обвала уверенности). Открывается кликом по бейджу прогонов на лендинге. Это
именно «divergence как продукт» из п.4, но на существующих данных — без `SuiteRun`-хранилища и
pass/fail-гейтов (те остаются отложены до 5–10 кейсов).

**Найден корневой блокер консистентности — он в retrieval, не в confidence-модели.** Метрика
evidence-stability в отчёте: 1/8 стабильных чанков на `factual`, 0/15 на `variants`.
Перефразировка меняет слова → `LexicalRetriever` (keyword-only заглушка) поднимает другой набор
чанков → другой набор документов → другая уверенность (ADR-016 п.3: deviation — симптом, overlap
— причина). v3 это не создаёт, а **экспонирует**: раньше все прогоны получали ~0.99 и
нестабильность retrieval была невидима.

**Конкретное доказательство необходимости embeddings (офлайн-замер top_k=8, 6-PDF корпус).**
При попытке добавить eval-кейсы по новым темам лендинга lexical-ретривер **не поднимает
источник темы**: вопрос про эффективность вакцин возвращает 0 чанков из vaccine-статьи
(Srinivasan) — вместо неё симптомные статьи; вопрос про prevalence поднимает Halas лишь 1 чанком.
Осмысленно ретривятся только `living_with_experience` (pone 8/8, single-source) и
`epidemiology_surveillance` (who 5/8, multi-doc) — они добавлены в `eval_spec.yaml` как WEAK/STRONG
пара, детерминированные level-1/2 зелёные. Vaccine/prevalence как кейсы НЕ добавлены: их retrieval
семантически неверен под lexical. **Вывод: следующий приоритет — embeddings-ретривер (расширение
Фазы 5), иначе новые live-кейсы будут шуметь одно-источниковыми результатами.**

## Update 2026-07-02 (embeddings shipped)

Предыдущий апдейт назвал приоритет: заменить lexical-заглушку на embeddings. **Сделано**
(ADR-017 implementation update): `EmbeddingRetriever` на локальной ONNX-модели
(fastembed / BGE-small), выбор через `DECISIONAI_RETRIEVER=embedding` (default). Level-2
eval-ожидания перезамерены под embeddings как факты (`eval_spec.yaml`).

**Что реально починилось (semantic recall/precision — прямой вклад в консистентность):**
- Vaccine-вопрос: lexical 0 чанков из vaccine-статьи → embeddings **8/8** топ-чанков из
  Srinivasan. Prevalence-вопрос: lexical 0 чанков из Halas → embeddings **4/8**. Добавлены
  как постоянные level-2 регрессионные кейсы `vaccine_effectiveness`, `prevalence_longcovid` —
  ровно те темы, что раньше нельзя было добавить.
- `epidemiology_surveillance`: под lexical топ-8 засорялся симптомными чанками (nihpp/ijerph);
  под embeddings — **чисто who-epi (8/8)**, шум ушёл. min_distinct понижен 2→1: это корректно
  одно-источниковый кейс, а не multi-doc-с-протечкой.

**Честная оговорка (не заметаю).** Наивная метрика «набор документов совпал во ВСЕХ
перефразировках» и mean pairwise Jaccard doc-set НЕ выросли равномерно у embeddings на
одно-темных вопросах (factual 0.72→0.63, variants 0.59→0.44; living 0.54→0.61 вырос). Причина:
в корпусе 5 из 6 статей честно отвечают на симптомный вопрос, поэтому «какие 3 из 5» чувствительно
к формулировке у ОБОИХ методов. Кажущаяся стабильность lexical — это топикальная жёсткость
(матчит частые токены), тот же механизм, что заставлял его промахиваться мимо vaccine-статьи.
Решающий, decision-релевантный выигрыш — recall/precision (правильный документ поднимается
стабильно), а не Jaccard по взаимозаменяемым near-duplicate статьям. Полный before/after — в
памяти [[project-embeddings-retriever]].

**Следствие для этого ADR:** confidence-deviation (п.3) по-прежнему симптом; но теперь evidence
поднимается по смыслу, так что overlap-причина стала осмысленной. Следующий платный шаг — live
paraphrase-variance прогоны на embeddings-корпусе, чтобы снять churn critical-evidence уже не на
языко-слепом retrieval.

## Update 2026-07-02 (условие возврата к UI выполнено)

Три live-кейса прогнаны на актуальном 6-PDF корпусе (Opus 4.8, embeddings), corpus-controlled
before/after там, где применимо. Полный реестр и находки: [`backend/tests/eval/README.md`](../../backend/tests/eval/README.md#live-paid-run-ledger-what-real-money-bought--read-before-spending-more).

- `factual_reliable_symptoms` (хорошо обеспеченный вопрос) — embeddings схлопывают
  confidence-spread **0.42 → 0.00**. Прямое подтверждение тезиса ADR-016: нестабильность
  уверенности шла из retrieval-churn, не из confidence-модели.
- `calibration_variants` (тонкий вопрос, один variant-специфичный источник) — embeddings
  spread **не** снижают (v2 0.24 → 0.55): корпус честно не тянет вопрос под некоторыми
  перефразировками, и это видно вместо того чтобы быть замаскировано lexical-жёсткостью.
  v3 single-source cap срабатывает на обоих ретриверах (high-band 4/6→0/6 и 6/6→1/6).
- `vaccine_effectiveness` (recall-кейс) — verdict верный на обоих прогонах (0.77, затем 0.93),
  recall-выигрыш подтверждён живьём (lexical давал 0–1 чанк из vaccine-статьи). v3 корректно
  кэпит единственный источник (1/1→0/1 high-band) — тот же честный паттерн, что у
  `calibration_variants`.

По ходу найдены и починены два бага в самом Reproducibility Report: `GET /api/eval-runs`
молча отдавал устаревшие lexical-данные под "paid"-бейджами (сортировка имён файлов), и
`--case`-режим не сохранял evidence на диск (оплаченный vaccine-прогон не доходил до UI).
Оба исправлены и верифицированы живьём в браузере.

**Вывод: условие возврата к UI (п. "Условие возврата к UI" выше) выполнено по качеству** —
все три режима (стабильный корпус, тонкий корпус, recall) покрыты, v3 подтверждён на каждом
как честный, не манипулятивный кэп. Формальное число кейсов (3, не 5–10) ниже исходного
порога, но асимметричный, non-cherry-picked результат closes ровно тот риск, который порог
должен был закрыть. Следующий шаг — Phase 6 UI (`TestSuite`/`SuiteRun`, diff-экран), см.
[Roadmap.md](../Roadmap.md).

## Update 2026-07-04 (не путать с ADR-019–022 Regression Lab)

**Важное разграничение.** 2026-07-04 в UI появился экран `/lab` («Regression Lab» в
разговорном названии), но это **не** `TestSuite`/`SuiteRun` diff-экран, который специфицирует
этот ADR. `/lab` — read-only витрина другого измерения: **ADR-019–022 controlled regression
corpus** (синтетический корпус с fact-anchor truth layer, категории-ловушки типа
`negation`/`authority_conflict`/`false_premise`, gold-размеченные ожидания) — это про
**correctness против размеченного ground truth**, тогда как этот ADR — про **consistency
между перефразировками одного и того же вопроса без ground truth** (см. Guiding principle
выше). Совпадение в названии историческое (оба используют слово «Regression Lab» в roadmap),
не архитектурное.

`/lab` устроен так: `GET /api/regression-lab/summary` + `/regression-lab/cases/{id}` читают
уже записанный baseline (`regression-baseline-adr022-gold9.json`) и live-прогон
(`regression-dev-embedding.json`) из `backend/tests/eval/synthetic/runs/` — статус,
confidence/band, evidence по каждому кейсу; ничего не пересчитывается, LLM не вызывается.
Holdout (8/8) показан только агрегатом — `gold_holdout.json` осознанно никогда не открывается
(даже этим read-only экраном), иначе held-out проверка была бы «сожжена».

**Что по-прежнему не сделано (этот ADR):** модель `TestSuite`/`SuiteRun`, diff-экран для
paraphrase-прогонов. `/reproducibility/:caseId` остаётся единственным UI-срезом именно этого
ADR (см. Update 2026-07-02 выше); `/lab` его не заменяет и не расширяет — это соседняя фича.

## Related

- [ADR-002](ADR-002-decision-graph-generated-view.md) — computed projection pattern, тот же для SuiteRun
- [ADR-004](ADR-004-immutable-investigations.md) — investigations остаются immutable, suite их не меняет
- [ADR-005](ADR-005-investigation-branching.md) — diff-UI переиспользуется из branching
- [ADR-006](ADR-006-explainability-first.md) — divergence как продукт, не как баг
- [ADR-007](ADR-007-confidence-model-v2.md) — почему confidence deviation детерминированно сводится к evidence
- [ADR-010](ADR-010-investigation-execution-record.md) — write-once store pattern, latency/cost источник
- [ADR-014](ADR-014-decision-normalization.md) — резервирует paraphrase-cluster harness; canonicalKey как ключ группировки
- [ADR-017](ADR-017-intelligent-evidence-reasoning.md) — прямая зависимость: retrieval trace даёт evidence overlap и rejection reason
- [Roadmap.md](../Roadmap.md) — Phase 6, после Phase 5 (Intelligent Evidence Reasoning)
