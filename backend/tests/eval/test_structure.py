"""Level 1 — structure / contract (deterministic, CI).

For each case, run the full offline pipeline (real ingestion + retrieval + a fake
reasoner echoing retrieved chunks) and assert the OUTPUT IS WELL-FORMED at every
layer: the fresh aggregate, the repository round-trip, and the API projection.

This is the layer that would have caught the provenance regression: the engine
populated document_id/page/chunk_id/hypothesis_id, but the mapping dropped them on
persist and the schema never exposed them. `require_provenance` checks all three
layers, so a drop anywhere fails here.
"""

import pytest

from . import _harness as H

_DATA, _CASES = H.load_spec()
_TOP_K = _DATA.get("top_k", 8)
_STRUCTURE_CASES = [c for c in _CASES if c.structure]


def _assert_aggregate_contract(agg, case, layer):
    exp = case.structure
    assert agg.status.value == "completed", f"{case.id}/{layer}: not completed"
    assert agg.hypotheses, f"{case.id}/{layer}: no hypotheses"

    assert agg.conclusion is not None, f"{case.id}/{layer}: no conclusion"
    conf = agg.conclusion.confidence.value
    assert 0.0 <= conf <= 1.0, f"{case.id}/{layer}: confidence {conf} out of range"
    assert agg.conclusion.confidence_model_version, f"{case.id}/{layer}: no model version"
    assert agg.conclusion.breakdown, f"{case.id}/{layer}: empty confidence breakdown"

    source_ids = {e.source_id for e in agg.evidence}
    assert set(agg.conclusion.supporting_evidence_ids) <= source_ids, (
        f"{case.id}/{layer}: conclusion cites evidence that isn't present"
    )

    if exp.get("min_evidence"):
        assert len(agg.evidence) >= exp["min_evidence"], (
            f"{case.id}/{layer}: {len(agg.evidence)} evidence < {exp['min_evidence']}"
        )

    if exp.get("require_provenance"):
        for e in agg.evidence:
            assert e.document_id, f"{case.id}/{layer}: empty document_id on {e.source_id}"
            assert e.page is not None, f"{case.id}/{layer}: None page on {e.source_id}"
            assert e.chunk_id, f"{case.id}/{layer}: empty chunk_id on {e.source_id}"
            assert e.hypothesis_id, f"{case.id}/{layer}: empty hypothesis_id on {e.source_id}"


@pytest.mark.parametrize("case", _STRUCTURE_CASES, ids=[c.id for c in _STRUCTURE_CASES])
def test_structure_contract(case):
    inv, readback, projection = H.run_offline_investigation(case, _TOP_K)

    _assert_aggregate_contract(inv, case, "fresh")
    _assert_aggregate_contract(readback, case, "readback")

    # The API projection must carry the same provenance (guards EvidenceOut).
    if case.structure.get("require_provenance"):
        for e in projection.evidence:
            assert e.document_id, f"{case.id}/api: empty document_id on {e.source_id}"
            assert e.page is not None, f"{case.id}/api: None page on {e.source_id}"
            assert e.chunk_id, f"{case.id}/api: empty chunk_id on {e.source_id}"
            assert e.hypothesis_id, f"{case.id}/api: empty hypothesis_id on {e.source_id}"
