"""Confidence model v4 (ADR-022): derivative dedup + authority weighting +
monotonic support. Deterministic domain tests, no infrastructure.
"""

from app.domain.confidence_model import (
    MODEL_VERSION_V4,
    SINGLE_SOURCE_CAP,
    assess_confidence_by_version,
    assess_confidence_v3,
    assess_confidence_v4,
)
from app.domain.investigation import EvidenceRef, EvidenceVerdict


def _ev(source_id, doc, excerpt, relevance=0.95, verdict=EvidenceVerdict.ACCEPTED,
        authority=""):
    return EvidenceRef(
        source_id=source_id, title=source_id, excerpt=excerpt, verdict=verdict,
        reason="r", relevance=relevance, document_id=doc, chunk_id=source_id,
        source_authority=authority,
    )


SYNDICATED = "Meridian Dynamics reported first-quarter 2026 revenue growth of 12 percent."


def test_syndicated_copies_cluster_into_one_voice_and_hit_the_cap():
    # Three documents, near-identical excerpts: v3 sees 3 independent docs
    # (0.99); v4 sees ONE cluster -> single-voice cap.
    evidence = (
        _ev("a", "press-q1", SYNDICATED, 0.98),
        _ev("b", "synd-a", SYNDICATED[:-1] + ", driven by contracts.", 0.95),
        _ev("c", "synd-b", SYNDICATED, 0.95),
    )
    v3 = assess_confidence_v3(evidence).score.value
    v4 = assess_confidence_v4(evidence).score.value
    assert v3 > 0.9, "precondition: v3 over-counts syndicated copies"
    assert v4 == SINGLE_SOURCE_CAP
    # The cap row makes the dedup explicit (ADR-006: breakdown reconciles).
    breakdown = assess_confidence_v4(evidence).breakdown
    assert any(f.delta < 0 and "independent" in f.detail for f in breakdown if f.delta)
    assert round(sum(f.delta for f in breakdown), 2) == round(v4, 2)


def test_genuinely_reworded_corroboration_stays_independent():
    evidence = (
        _ev("a", "spec", "The Atlas-9 has a maximum payload capacity of 9 kilograms.", 1.0),
        _ev("b", "press", "The recently launched Atlas-9 carries payloads of up to 9 kilograms", 0.85),
    )
    v4 = assess_confidence_v4(evidence)
    assert v4.score.value > SINGLE_SOURCE_CAP  # two voices -> no cap


def test_same_document_still_one_voice():
    evidence = (
        _ev("a", "doc1", "Completely different first excerpt about the finding.", 1.0),
        _ev("b", "doc1", "Another unrelated wording elsewhere in the same paper.", 0.9),
    )
    assert assess_confidence_v4(evidence).score.value == SINGLE_SOURCE_CAP


def test_no_weak_penalty_accepted_evidence_never_subtracts():
    strong_only = (_ev("a", "d1", "Strong statement of the finding.", 0.9),)
    with_weak = strong_only + (
        _ev("b", "d2", "A related but weaker on-topic statement.", 0.5),
    )
    v4_strong = assess_confidence_v4(strong_only).score.value
    v4_both = assess_confidence_v4(with_weak).score.value
    assert v4_both >= v4_strong, "ADR-018 §1: accepted evidence must not lower confidence"
    assert all(
        f.delta >= 0 for f in assess_confidence_v4(with_weak).breakdown if f.kind == "support"
    )


def test_authority_scales_support_and_contradiction_symmetrically():
    directive_support = (
        _ev("a", "memo", "The battery is not approved below minus 10 Celsius.", 1.0,
            authority="official_policy"),
        _ev("c", "spec9", "Independent corroboration in different words entirely.", 0.8,
            authority="specification"),
        _ev("b", "forum", "We flew it at minus 20 all winter no problem.", 0.5,
            verdict=EvidenceVerdict.CONTRADICTS, authority="forum_post"),
    )
    neutral = (
        directive_support[0],
        directive_support[1],
        _ev("b", "forum", "We flew it at minus 20 all winter no problem.", 0.5,
            verdict=EvidenceVerdict.CONTRADICTS),
    )
    weighted = assess_confidence_v4(directive_support).score.value
    unweighted = assess_confidence_v4(neutral).score.value
    assert weighted > unweighted, "forum contradiction must weigh less than a neutral one"

    forum_support = (_ev("a", "forum", "Trust me it works great.", 0.9, authority="forum_post"),)
    strong_support = (_ev("a", "forum", "Trust me it works great.", 0.9),)
    assert (
        assess_confidence_v4(forum_support).score.value
        < assess_confidence_v4(strong_support).score.value
    ), "forum support must weigh less than unknown-authority support"


def test_unknown_authority_is_neutral_and_replay_safe():
    # Pre-v4 evidence has no labels: v4 must not crash and must weigh 1.0.
    evidence = (
        _ev("a", "d1", "First voice, its own wording.", 0.9, authority=""),
        _ev("b", "d2", "Second voice, different wording again.", 0.9, authority="weird-label"),
    )
    result = assess_confidence_v4(evidence)
    assert result.version == MODEL_VERSION_V4
    assert result.score.value > SINGLE_SOURCE_CAP


def test_registry_dispatches_v4():
    evidence = (_ev("a", "d1", "One voice.", 0.9),)
    assert assess_confidence_by_version("v4", evidence).version == "v4"
    # Unknown versions still fall back to v2 (safe default).
    assert assess_confidence_by_version("v99", evidence).version == "v2"


def test_rejected_evidence_has_no_effect():
    base = (_ev("a", "d1", "One voice.", 0.9),)
    with_rejected = base + (
        _ev("x", "d9", "Off-topic thing.", 0.9, verdict=EvidenceVerdict.REJECTED),
    )
    assert (
        assess_confidence_v4(base).score.value
        == assess_confidence_v4(with_rejected).score.value
    )
