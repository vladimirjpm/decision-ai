"""Level 2 — retrieval expectations (deterministic, CI).

For each case in eval_spec.yaml, run the production EmbeddingRetriever (fastembed
/ BGE-small, local ONNX — no network after the one-time model download, no LLM)
against the fixture corpus and assert the documents that MUST surface actually
do, and that enough distinct documents come back. Catches retrieval regressions
(the known Phase-5 bottleneck) — including the semantic-recall wins that lexical
could not deliver (vaccine_effectiveness, prevalence_longcovid).
"""

import pytest

from . import _harness as H

_DATA, _CASES = H.load_spec()
_TOP_K = _DATA.get("top_k", 8)
_RETRIEVAL_CASES = [c for c in _CASES if c.retrieval]


@pytest.fixture(scope="module")
def store():
    # Ingest the corpus once for the whole module, embedding at ingest so the
    # semantic retriever reads stored vectors (ingestion is the slow part).
    _session, store = H.ingested_store(embed=True)
    return store


@pytest.mark.parametrize("case", _RETRIEVAL_CASES, ids=[c.id for c in _RETRIEVAL_CASES])
def test_retrieval_expectations(store, case):
    selected = H.selected_chunks(store, case.question, _TOP_K)
    assert selected, f"{case.id}: retrieval returned nothing"

    docs = {c.document_id for c in selected}
    for must in case.retrieval.get("must_include_documents", []):
        assert must in docs, f"{case.id}: expected '{must}' in top-{_TOP_K} {docs}"

    min_distinct = case.retrieval.get("min_distinct_documents")
    if min_distinct is not None:
        assert len(docs) >= min_distinct, f"{case.id}: {len(docs)} distinct docs < {min_distinct}"

    # Every retrieved chunk carries the provenance the downstream contract needs.
    for c in selected:
        assert c.document_id, f"{case.id}: chunk with empty document_id"
        assert c.chunk_id, f"{case.id}: chunk with empty chunk_id"
        assert c.page is not None, f"{case.id}: chunk with no page"
