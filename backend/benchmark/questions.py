"""Business questions used by the benchmark, keyed for the dataset.

These are stable identifiers so scenarios reference a question by key. As the
dataset grows (Phase 2+), add more questions here; the documents they draw on
live in the evidence source catalog (and later, real ingested corpora).
"""

from __future__ import annotations

from app.domain.investigation import InvestigationQuestion
from app.infrastructure.reasoning.catalog import DEMO_QUESTION

QUESTIONS: dict[str, InvestigationQuestion] = {
    "ai-risk": DEMO_QUESTION,
}
