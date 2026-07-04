"""Primary TelemetryStore: persists the ExecutionRecord summary in PostgreSQL.

Write-once (ADR-004 / ADR-010): ``add`` only ever inserts. ``get`` re-derives the
aggregate-derivable fields from the supplied Investigation.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.application.telemetry import InvestigationTelemetry
from app.domain.investigation import Investigation

from .models import InvestigationTelemetryModel
from .telemetry_mapping import model_to_telemetry, telemetry_to_model


class SqlAlchemyTelemetryStore:
    """Implements application.ports.TelemetryStore against Postgres."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, telemetry: InvestigationTelemetry) -> None:
        self._session.add(telemetry_to_model(telemetry))
        self._session.commit()

    def get(self, investigation: Investigation) -> InvestigationTelemetry | None:
        model = self._session.get(InvestigationTelemetryModel, investigation.id)
        if model is None:
            return None
        return model_to_telemetry(model, investigation)
