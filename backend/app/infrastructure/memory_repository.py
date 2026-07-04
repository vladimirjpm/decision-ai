"""In-memory repository — for fast unit tests of the domain/application only.

The primary adapter is SqlAlchemyInvestigationRepository (PostgreSQL). This
exists so domain and use-case tests can run without a database.
"""

from __future__ import annotations

from app.application.errors import InvestigationNotFound
from app.application.telemetry import InvestigationTelemetry
from app.domain.investigation import Investigation


class InMemoryTelemetryStore:
    """In-memory TelemetryStore for tests (no database)."""

    def __init__(self) -> None:
        self._store: dict[str, InvestigationTelemetry] = {}

    def add(self, telemetry: InvestigationTelemetry) -> None:
        self._store[telemetry.investigation_id] = telemetry

    def get(self, investigation: Investigation) -> InvestigationTelemetry | None:
        return self._store.get(investigation.id)


class InMemoryInvestigationRepository:
    def __init__(self) -> None:
        self._store: dict[str, Investigation] = {}

    def add(self, investigation: Investigation) -> None:
        self._store[investigation.id] = investigation

    def get(self, investigation_id: str) -> Investigation:
        try:
            return self._store[investigation_id]
        except KeyError:
            raise InvestigationNotFound(investigation_id)

    def list_tree(self, root_id: str) -> list[Investigation]:
        if root_id not in self._store:
            raise InvestigationNotFound(root_id)
        collected = {root_id: self._store[root_id]}
        frontier = [root_id]
        while frontier:
            next_frontier: list[str] = []
            for inv in self._store.values():
                if inv.parent_id in frontier and inv.id not in collected:
                    collected[inv.id] = inv
                    next_frontier.append(inv.id)
            frontier = next_frontier
        return list(collected.values())
