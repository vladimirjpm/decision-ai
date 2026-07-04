"""Run benchmark scenarios through the real Decision Engine pipeline.

The engine is injected, so the same scenarios run against the scripted engine
today and a real LLM engine later. An in-memory repository is used — the
benchmark exercises domain + application + engine, no database required.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.application.ports import ReasoningEngine
from app.application.use_cases import ChallengeInvestigation, CreateInvestigation
from app.domain.investigation import ExcludeEvidence, IncludeRejectedEvidence
from app.infrastructure.memory_repository import InMemoryInvestigationRepository

from .questions import QUESTIONS
from .scoring import ScenarioResult, score

DATASET = Path(__file__).parent / "dataset" / "scenarios.json"


def load_scenarios(path: Path = DATASET) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def _challenge(spec: dict):
    source = spec["source"]
    if spec["type"] == "include":
        return IncludeRejectedEvidence(source)
    return ExcludeEvidence(source)


def run_scenario(scenario: dict, engine: ReasoningEngine) -> ScenarioResult:
    repo = InMemoryInvestigationRepository()
    question = QUESTIONS[scenario["question"]]

    root = CreateInvestigation(repo, engine).execute(question)
    target = root
    if scenario.get("challenge"):
        target = ChallengeInvestigation(repo, engine).execute(
            root.id, _challenge(scenario["challenge"])
        )
    return score(scenario, target)


def run_all(engine: ReasoningEngine, path: Path = DATASET) -> list[ScenarioResult]:
    return [run_scenario(s, engine) for s in load_scenarios(path)]
