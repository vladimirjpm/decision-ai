"""Investigation tree: the root investigation plus its branch descendants,
each annotated with its confidence and the delta vs its parent.

This is a read-model for the left-rail tree in the UI. It derives everything
from the stored Investigations (Case = root investigation for now).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from .ports import InvestigationRepository


@dataclass(frozen=True)
class TreeNode:
    id: str
    parent_id: Optional[str]
    conclusion_label: str
    confidence: Optional[float]
    confidence_delta: Optional[float]
    challenge_description: Optional[str]
    created_at: datetime


class GetInvestigationTree:
    def __init__(self, repo: InvestigationRepository) -> None:
        self._repo = repo

    def execute(self, root_id: str) -> list[TreeNode]:
        investigations = self._repo.list_tree(root_id)
        by_id = {i.id: i for i in investigations}

        nodes: list[TreeNode] = []
        for inv in sorted(investigations, key=lambda i: i.created_at):
            confidence = inv.conclusion.confidence.value if inv.conclusion else None

            delta: Optional[float] = None
            parent = by_id.get(inv.parent_id) if inv.parent_id else None
            if parent and parent.conclusion and inv.conclusion:
                delta = round(
                    inv.conclusion.confidence.value
                    - parent.conclusion.confidence.value,
                    4,
                )

            nodes.append(
                TreeNode(
                    id=inv.id,
                    parent_id=inv.parent_id,
                    conclusion_label=inv.conclusion.text if inv.conclusion else "",
                    confidence=confidence,
                    confidence_delta=delta,
                    challenge_description=inv.challenge_description,
                    created_at=inv.created_at,
                )
            )
        return nodes
