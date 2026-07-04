# ADR-003: Evidence is Referenced, Not Embedded

**Date:** 2026-06-27
**Status:** Accepted

---

## Context

Evidence can be extracted from the same source document by multiple investigations.

The question is whether evidence (the extracted information) is embedded within a single Investigation or references a shared Evidence Source.

## Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **Evidence embedded in Investigation** | Simple ownership; no cross-aggregate references | Duplicate extraction; same source processed multiple times; no reuse |
| **Evidence references Evidence Source** | Source processed once; reuse across investigations; clear provenance | Evidence lives inside Investigation but points outside the aggregate boundary |

## Decision

Evidence belongs to an Investigation but **references** an external Evidence Source rather than embedding source content.

## Rationale

The same source document (annual report, code file, incident log) may contribute evidence to multiple investigations.

Referencing preserves traceability — every piece of evidence points to its origin — while avoiding duplication of source ingestion and storage.

## Consequences

**Positive:**
- Evidence Source is ingested once; multiple investigations can reference it.
- Complete provenance chain: Conclusion → Evidence → Evidence Source.
- Storage efficient for large corpora (e.g., thousands of annual reports).

**Negative / trade-offs:**
- Evidence queries may require joining across aggregate boundaries.
- Evidence Source lifecycle (update, deletion) must be handled carefully to avoid breaking traceability.

**Open question:**
- See [Open Questions — Evidence](../OpenQuestions.md#evidence): how should evidence freshness and reliability be handled?
