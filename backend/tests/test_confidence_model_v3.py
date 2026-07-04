"""Confidence model v3 (ADR-018): grouping by document, diminishing returns
within a document, and a single-independent-source cap. Guards the exact bug the
paraphrase baseline measured — N chunks from one document should NOT read as high
certainty."""

from app.domain.confidence_model import (
    SINGLE_SOURCE_CAP,
    assess_confidence,
    assess_confidence_by_version,
    assess_confidence_v3,
)
from app.domain.investigation import EvidenceRef, EvidenceVerdict


def _ev(
    source_id: str,
    document_id: str,
    relevance: float,
    verdict: EvidenceVerdict = EvidenceVerdict.ACCEPTED,
) -> EvidenceRef:
    return EvidenceRef(
        source_id=source_id,
        title=f"{document_id} chunk",
        excerpt="…",
        verdict=verdict,
        reason="…",
        relevance=relevance,
        document_id=document_id,
    )


_C = EvidenceVerdict.CONTRADICTS


def test_single_document_is_capped_and_below_v2():
    # 4 strong chunks, all from ONE document.
    ev = [
        _ev("d1:c1", "D1", 0.9),
        _ev("d1:c2", "D1", 0.9),
        _ev("d1:c3", "D1", 0.85),
        _ev("d1:c4", "D1", 0.8),
    ]
    v2 = assess_confidence(ev).score.value
    v3 = assess_confidence_v3(ev).score.value

    assert v2 >= 0.99  # v2 over-counts to the ceiling
    assert v3 <= SINGLE_SOURCE_CAP + 1e-9  # v3 caps a single-source verdict
    assert v3 < v2  # the fix: one document no longer reads as near-certainty


def test_two_documents_beat_one():
    one_doc = [_ev("d1:c1", "D1", 0.9), _ev("d1:c2", "D1", 0.9)]
    two_docs = [_ev("d1:c1", "D1", 0.9), _ev("d2:c1", "D2", 0.9)]
    assert assess_confidence_v3(two_docs).score.value > assess_confidence_v3(one_doc).score.value


def test_diminishing_returns_within_document():
    a = assess_confidence_v3([_ev("d1:c1", "D1", 0.9)])
    # support delta of the single support row
    support_a = next(f.delta for f in a.breakdown if f.kind == "support")

    b = assess_confidence_v3([_ev("d1:c1", "D1", 0.9), _ev("d1:c2", "D1", 0.9)])
    supports_b = sorted((f.delta for f in b.breakdown if f.kind == "support"), reverse=True)
    # second chunk in the same doc contributes strictly less than the first
    assert supports_b[1] < supports_b[0]
    # and two same-doc chunks together add less than twice one chunk (no double count)
    assert sum(supports_b) < 2 * support_a


def test_breakdown_reconciles_to_score_with_cap():
    ev = [_ev("d1:c1", "D1", 0.9), _ev("d1:c2", "D1", 0.9), _ev("d1:c3", "D1", 0.9)]
    a = assess_confidence_v3(ev)
    assert any(f.kind == "cap" for f in a.breakdown)  # cap row present
    assert round(sum(f.delta for f in a.breakdown), 4) == round(a.score.value, 4)


def test_contradiction_grouped_and_diminishing_within_document():
    # 3 contradicting chunks from ONE document must not penalise 3× — same
    # over-counting fix as support, applied symmetrically.
    b = assess_confidence_v3(
        [
            _ev("d1:c1", "D1", 0.9, _C),
            _ev("d1:c2", "D1", 0.9, _C),
            _ev("d1:c3", "D1", 0.9, _C),
        ]
    )
    penalties = sorted((f.delta for f in b.breakdown if f.kind == "contradict"))
    # all negative, and each further chunk contributes less magnitude than the first
    assert all(d < 0 for d in penalties)
    assert abs(penalties[0]) > abs(penalties[1]) > abs(penalties[2])  # decay
    one = assess_confidence_v3([_ev("d1:c1", "D1", 0.9, _C)])
    one_pen = next(f.delta for f in one.breakdown if f.kind == "contradict")
    assert abs(sum(penalties)) < 3 * abs(one_pen)  # no 3× over-count


def test_equal_strong_support_and_contradiction_stays_neutral():
    # ChatGPT's case: 2 strong docs support, 2 strong docs contradict. Confidence
    # must NOT read high just because supporting chunks exist — they cancel.
    ev = [
        _ev("s1", "S1", 0.9),
        _ev("s2", "S2", 0.9),
        _ev("c1", "C1", 0.9, _C),
        _ev("c2", "C2", 0.9, _C),
    ]
    score = assess_confidence_v3(ev).score.value
    assert score < 0.70  # not high
    assert abs(score - 0.50) < 0.05  # roughly back at the neutral prior


def test_weak_only_dilutes_below_prior():
    weak = assess_confidence_v3([_ev("d1:c1", "D1", 0.3), _ev("d1:c2", "D1", 0.3)])
    assert weak.score.value < 0.50  # below the neutral prior
    assert all(f.kind != "cap" for f in weak.breakdown)  # no support → no cap


def test_version_and_registry():
    ev = [_ev("d1:c1", "D1", 0.9)]
    assert assess_confidence_v3(ev).version == "v3"
    assert assess_confidence_by_version("v3", ev).version == "v3"
    assert assess_confidence_by_version("v2", ev).version == "v2"
    # unknown version → safe default v2, never crash
    assert assess_confidence_by_version("bogus", ev).version == "v2"
