"""Application-level errors (orchestration concerns, not domain rules)."""


class ApplicationError(Exception):
    pass


class InvestigationNotFound(ApplicationError):
    def __init__(self, investigation_id: str) -> None:
        super().__init__(f"investigation {investigation_id} not found")
        self.investigation_id = investigation_id


class CannotCompareRootInvestigation(ApplicationError):
    """Comparison needs a branch (an Investigation with a parent)."""
