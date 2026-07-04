"""Primary repository: persists the Investigation aggregate in PostgreSQL."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.errors import InvestigationNotFound
from app.domain.investigation import Investigation

from .mapping import investigation_to_model, model_to_investigation
from .models import InvestigationModel


class SqlAlchemyInvestigationRepository:
    """Implements application.ports.InvestigationRepository against Postgres.

    Completed Investigations are immutable (ADR-004), so `add` only ever
    inserts a new aggregate (the original or a freshly created branch) — there
    is no update path by design.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, investigation: Investigation) -> None:
        self._session.add(investigation_to_model(investigation))
        self._session.commit()

    def get(self, investigation_id: str) -> Investigation:
        model = self._session.get(InvestigationModel, investigation_id)
        if model is None:
            raise InvestigationNotFound(investigation_id)
        return model_to_investigation(model)

    def list_tree(self, root_id: str) -> list[Investigation]:
        root = self._session.get(InvestigationModel, root_id)
        if root is None:
            raise InvestigationNotFound(root_id)
        # Breadth-first walk down parent_id. Fine for MVP volumes; a recursive
        # CTE would be the scale-up path.
        collected: dict[str, InvestigationModel] = {root.id: root}
        frontier = [root.id]
        while frontier:
            rows = (
                self._session.execute(
                    select(InvestigationModel).where(
                        InvestigationModel.parent_id.in_(frontier)
                    )
                )
                .scalars()
                .all()
            )
            frontier = []
            for row in rows:
                if row.id not in collected:
                    collected[row.id] = row
                    frontier.append(row.id)
        return [model_to_investigation(m) for m in collected.values()]
