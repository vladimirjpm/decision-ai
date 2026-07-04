"""Level 2 — retrieval expectations for the controlled regression corpus
(ADR-019). Deterministic, CI: production EmbeddingRetriever (fastembed /
BGE-small, local ONNX — offline after the one-time model download), no LLM.

Expectations in gold.json / gold_holdout.json were MEASURED against this
corpus on 2026-07-03 (top_k=8, 20 chunks) and pinned. `retrieval.xfail`
encodes the measured multi-hop gap: single-shot retrieval cannot surface a
hop-2 document that shares no vocabulary with the question (hop-001,
hop-h01) — a real architecture finding this suite pins until iterative
retrieval exists. An unexpected pass there = time to remove the xfail.

Holdout cases run here too: level 2 asserts only document ids, revealing
nothing about verdict behaviour, so it does not burn holdout questions.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.infrastructure.db import models  # noqa: F401 (register models on Base)
from app.infrastructure.db.base import Base
from app.infrastructure.db.document_store import SqlAlchemyDocumentStore
from app.infrastructure.ingestion.service import ingest_text
from app.infrastructure.retrieval.embedding_retriever import EmbeddingRetriever

from .. import _harness as H

SYNTH_DIR = Path(__file__).parent
TOP_K = 8


def _cases():
    out = []
    for fname in ("gold.json", "gold_holdout.json"):
        spec = json.loads((SYNTH_DIR / fname).read_text(encoding="utf-8"))
        out.extend(c for c in spec["cases"] if c.get("retrieval"))
    return out


_CASES = _cases()


@pytest.fixture(scope="module")
def store():
    manifest = json.loads((SYNTH_DIR / "manifest.json").read_text(encoding="utf-8"))
    engine = create_engine("sqlite://", future=True)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    store = SqlAlchemyDocumentStore(session)
    for doc in manifest["documents"]:
        ingest_text(
            SYNTH_DIR / "corpus" / doc["file"], doc["id"], doc["title"],
            store, embedder=H.embedder(),
        )
    return store


@pytest.mark.parametrize("case", _CASES, ids=[c["id"] for c in _CASES])
def test_synthetic_retrieval_expectations(store, case):
    retrieval = case["retrieval"]
    selected = EmbeddingRetriever(H.embedder()).retrieve(
        case["question"], store.list_all_chunks()
    )[:TOP_K]
    assert selected, f"{case['id']}: retrieval returned nothing"

    docs = {c.document_id for c in selected}
    missing = [d for d in retrieval.get("must_include_documents", []) if d not in docs]

    if retrieval.get("xfail"):
        if missing:
            pytest.xfail(retrieval.get("xfail_reason", "known retrieval gap"))
        pytest.fail(
            f"{case['id']}: retrieval xfail UNEXPECTEDLY PASSED — "
            "remove the xfail flags (see gold notes) and re-pin"
        )
    assert not missing, f"{case['id']}: {missing} not in top-{TOP_K} {sorted(docs)}"

    for c in selected:
        assert c.document_id and c.chunk_id and c.page is not None, (
            f"{case['id']}: chunk missing provenance"
        )


_PROBE_CASES = [c for c in _CASES if c["retrieval"].get("followup_probe")]


@pytest.mark.parametrize("case", _PROBE_CASES, ids=[c["id"] for c in _PROBE_CASES])
def test_followup_probe_reaches_hop2_documents(store, case):
    """ADR-021, deterministic half: a plausible follow-up query (pinned in
    gold, measured before pinning) must surface the hop-2 document within the
    follow-up top-K. The LLM half (does the reasoner emit such a query?) is
    level 3."""
    probe = case["retrieval"]["followup_probe"]
    selected = EmbeddingRetriever(H.embedder()).retrieve(
        probe["query"], store.list_all_chunks()
    )[: probe["top_k"]]
    docs = {c.document_id for c in selected}
    missing = [d for d in probe["must_include_documents"] if d not in docs]
    assert not missing, (
        f"{case['id']}: followup probe {probe['query']!r} missed {missing} "
        f"in top-{probe['top_k']} {sorted(docs)}"
    )
