# Investigation Lifecycle  [Investigation Lifecycle](https://app.eraser.io/workspace/Rnv6GIDEL8yvdJOgeMpH?diagram=daOZfEeO9rIm8kYhahnXn)

Every Investigation follows a structured lifecycle.

The platform transforms an initial business question into a transparent, evidence-based conclusion through a sequence of investigation stages.

Each stage contributes to the final conclusion while preserving traceability and explainability throughout the investigation.

---

## Lifecycle Stages

| Stage | Description |
|-------|-------------|
| **Question** | User submits a business question; Investigation Question is created |
| **Hypothesis Formation** | The engine generates candidate hypotheses to evaluate |
| **Evidence Collection** | Relevant evidence is gathered from Evidence Sources |
| **Evidence Evaluation** | Evidence is accepted, rejected or flagged as contradictory per hypothesis |
| **Reasoning** | Confidence evolves as evidence accumulates; reasoning summaries are recorded |
| **Conclusion** | A traceable conclusion is produced, linked to supporting evidence |
| **Challenge / Branch** | User challenges trigger Investigation Branches; original remains immutable |
| **Comparison** | Multiple branches can be compared side by side |

---

## Branching

Every meaningful user challenge creates an **Investigation Branch**.

A branch:

- inherits the original Investigation's context;
- diverges at the point of the challenge;
- evolves independently;
- can be compared against the original or other branches.

The original Investigation is never modified.

---

## Immutability Guarantee

Completed investigations are immutable by design (see [ADR-004](ADR/ADR-004-immutable-investigations.md)).

This ensures:

- full audit trail;
- reproducibility;
- independent verifiability of every conclusion.
