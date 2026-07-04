"""The seed corpus for Phase 1.

In production these would be ingested EvidenceSources (thousands of annual
reports). For the walking skeleton it's a small fixed catalog, which is also
what `seed.py` writes into the evidence_sources table.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.investigation import InvestigationQuestion


@dataclass(frozen=True)
class SourceRecord:
    id: str
    title: str
    excerpt: str


# The single demo question for Phase 1.
DEMO_QUESTION = InvestigationQuestion(
    text="Show how AI regulation risk evolved in corporate annual reports.",
    assumptions=(),
    constraints=("Prefer primary financial filings (10-K) over voluntary reports.",),
)

# The candidate sources the engine evaluates. E3 is the one a user can
# challenge: it starts rejected, and including it changes the conclusion.
SOURCES: dict[str, SourceRecord] = {
    "E1": SourceRecord(
        "E1",
        "Acme Corp — 2023 10-K, Risk Factors",
        "Introduces a dedicated 'Artificial Intelligence regulation' risk "
        "factor and a board-level AI governance committee.",
    ),
    "E2": SourceRecord(
        "E2",
        "Acme Corp — 2022 10-K, Risk Factors",
        "Mentions artificial intelligence once, in passing, with no dedicated "
        "risk factor.",
    ),
    "E3": SourceRecord(
        "E3",
        "Acme Corp — 2021 Sustainability Report",
        "Voluntary pledge to develop AI 'ethically and responsibly'; no "
        "financial detail.",
    ),
    "E4": SourceRecord(
        "E4",
        "Globex Inc — 2023 10-K, Legal Proceedings",
        "Discloses active litigation risk tied to an AI-driven product "
        "decision.",
    ),
    "E5": SourceRecord(
        "E5",
        "TechPress — news article, 2023",
        "Op-ed speculating that AI regulation 'could reshape' corporate "
        "disclosure.",
    ),
}
