"""End-to-end test of the wow-path through the real domain + application,
using the in-memory repository (no database needed)."""

from app.application.comparison import CompareInvestigations
from app.application.tree import GetInvestigationTree
from app.application.use_cases import ChallengeInvestigation, CreateInvestigation
from app.domain.investigation import (
    EvidenceVerdict,
    ExcludeEvidence,
    IncludeRejectedEvidence,
)
from app.infrastructure.memory_repository import InMemoryInvestigationRepository
from app.infrastructure.reasoning.catalog import DEMO_QUESTION
from app.infrastructure.reasoning.scripted import ScriptedReasoningEngine


def _wire():
    repo = InMemoryInvestigationRepository()
    engine = ScriptedReasoningEngine()
    return repo, engine


def test_create_completes_with_traceable_conclusion():
    repo, engine = _wire()
    inv = CreateInvestigation(repo, engine).execute(DEMO_QUESTION)

    assert inv.status.value == "completed"
    assert inv.conclusion is not None
    # Confidence is computed deterministically by the domain model (v2: neutral
    # 0.50 prior + evidence).
    assert inv.conclusion.confidence.value == 0.85
    assert inv.conclusion.breakdown  # breakdown is populated for explainability
    assert inv.conclusion.confidence_model_version == "v2"  # score is attributable
    # E3 starts rejected — that's what makes it challengeable.
    assert inv.evidence_by_id("E3").verdict is EvidenceVerdict.REJECTED


def test_challenge_creates_branch_without_touching_original():
    repo, engine = _wire()
    original = CreateInvestigation(repo, engine).execute(DEMO_QUESTION)

    branch = ChallengeInvestigation(repo, engine).execute(
        original.id, IncludeRejectedEvidence("E3")
    )

    assert branch.parent_id == original.id
    assert branch.id != original.id
    # Original is untouched (ADR-004): re-fetch and check E3 still rejected.
    assert repo.get(original.id).evidence_by_id("E3").verdict is EvidenceVerdict.REJECTED
    # Branch now accepts E3.
    assert branch.evidence_by_id("E3").verdict is EvidenceVerdict.ACCEPTED


def test_comparison_shows_confidence_drop_and_verdict_change():
    repo, engine = _wire()
    original = CreateInvestigation(repo, engine).execute(DEMO_QUESTION)
    branch = ChallengeInvestigation(repo, engine).execute(
        original.id, IncludeRejectedEvidence("E3")
    )

    comparison = CompareInvestigations(repo).execute(branch.id)

    assert comparison.confidence_before == 0.85
    assert comparison.confidence_after == 0.65
    assert comparison.confidence_delta == -0.2
    assert "E3" in comparison.newly_supporting
    changes = {c.source_id: (c.old_verdict, c.new_verdict) for c in comparison.verdict_changes}
    assert changes["E3"] == ("rejected", "accepted")


def test_each_challenge_point_gives_a_meaningful_distinct_diff():
    """Every challengeable evidence yields a different, non-empty confidence move."""
    repo, engine = _wire()
    base = CreateInvestigation(repo, engine).execute(DEMO_QUESTION)
    assert base.conclusion.confidence.value == 0.85  # v2: neutral 0.50 prior

    def confidence_after(challenge):
        branch = ChallengeInvestigation(repo, engine).execute(base.id, challenge)
        return branch.conclusion.confidence.value

    assert confidence_after(IncludeRejectedEvidence("E3")) == 0.65    # dilution (65%)
    assert confidence_after(IncludeRejectedEvidence("E5")) == 0.738   # disputed, weaker (74%)
    assert confidence_after(ExcludeEvidence("E4")) == 0.612           # lost a supporter (61%)
    assert confidence_after(ExcludeEvidence("E2")) == 0.99            # counter-signal gone; capped <100%


def test_tree_contains_root_and_branches_with_deltas():
    repo, engine = _wire()
    root = CreateInvestigation(repo, engine).execute(DEMO_QUESTION)
    ChallengeInvestigation(repo, engine).execute(root.id, IncludeRejectedEvidence("E3"))
    ChallengeInvestigation(repo, engine).execute(root.id, ExcludeEvidence("E2"))

    nodes = GetInvestigationTree(repo).execute(root.id)
    assert len(nodes) == 3  # root + 2 branches
    root_node = next(n for n in nodes if n.id == root.id)
    assert root_node.parent_id is None
    assert root_node.confidence_delta is None
    branch_deltas = sorted(n.confidence_delta for n in nodes if n.parent_id == root.id)
    assert branch_deltas == [-0.2, 0.14]  # E3 down, E2 up
