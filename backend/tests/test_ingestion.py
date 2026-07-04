"""ADR-017 step 1: minimal ingestion — chunker (pure) + full PDF -> store pipeline.

Uses SQLite in-memory for the store, same pattern as test_telemetry_persistence.py.
"""

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.infrastructure.db import models  # noqa: F401 (register models on Base)
from app.infrastructure.db.base import Base
from app.infrastructure.db.document_store import SqlAlchemyDocumentStore
from app.infrastructure.ingestion.chunker import chunk_pages
from app.infrastructure.ingestion.pdf_reader import extract_pages
from app.infrastructure.ingestion.service import ingest_pdf

FIXTURE_PDF = Path(__file__).parent / "fixtures" / "sample.pdf"


def _session():
    engine = create_engine("sqlite://", future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)()


# --- chunker: pure logic, no I/O ------------------------------------------


def test_chunk_pages_assigns_page_and_position():
    pages = ["Para one.\n\nPara two.", "Only paragraph on page two."]
    chunks = chunk_pages("doc1", pages, max_chars=1000)

    assert [c.page for c in chunks] == [1, 2]
    assert [c.position for c in chunks] == [1, 1]
    assert chunks[0].chunk_id == "doc1:p1:c1"
    assert "Para one." in chunks[0].text and "Para two." in chunks[0].text


def test_chunk_pages_splits_on_max_chars():
    long_para_a = "A" * 800
    long_para_b = "B" * 800
    chunks = chunk_pages("doc1", [f"{long_para_a}\n\n{long_para_b}"], max_chars=1000)

    assert len(chunks) == 2
    assert chunks[0].text == long_para_a
    assert chunks[1].text == long_para_b
    assert [c.position for c in chunks] == [1, 2]


def test_chunk_pages_skips_blank_pages():
    chunks = chunk_pages("doc1", ["Real content.", "   \n\n  "], max_chars=1000)

    assert len(chunks) == 1


def test_chunk_pages_splits_unbroken_page_on_sentence_boundaries():
    # Simulates a multi-column PDF page with no blank-line paragraph breaks —
    # pdf_reader's layout extraction reduces but doesn't guarantee these.
    # Without the safety net this would be one 2000+ char chunk.
    sentences = [f"This is sentence number {i}." for i in range(40)]
    unbroken_page = " ".join(sentences)  # single "paragraph", no \n\n at all
    assert len(unbroken_page) > 1000

    chunks = chunk_pages("doc1", [unbroken_page], max_chars=500)

    assert len(chunks) > 1
    assert all(len(c.text) <= 500 for c in chunks)
    # No sentence was cut in half — each chunk starts/ends on a full sentence.
    for c in chunks:
        assert c.text.strip().endswith(".")
    # Reassembling the chunks recovers every sentence, nothing dropped.
    rejoined = " ".join(c.text for c in chunks)
    assert rejoined == unbroken_page


def test_split_oversized_hard_slices_when_no_sentence_boundaries():
    # Pathological case: garbled column text with no punctuation at all.
    from app.infrastructure.ingestion.chunker import _split_oversized

    garbled = "x" * 2500
    pieces = _split_oversized(garbled, max_chars=1000)

    assert all(len(p) <= 1000 for p in pieces)
    assert "".join(pieces) == garbled


# --- pdf_reader: real PDF parsing ------------------------------------------


def test_extract_pages_reads_fixture_pdf():
    pages = extract_pages(FIXTURE_PDF)

    assert len(pages) == 2
    assert "AI regulation risk" in pages[0]
    assert "Legal Proceedings" in pages[1]


# --- full pipeline: PDF -> chunks -> stored -> retrievable -----------------


def test_ingest_pdf_stores_chunks_retrievable_by_document_id():
    session = _session()
    store = SqlAlchemyDocumentStore(session)

    chunks = ingest_pdf(FIXTURE_PDF, "acme-2023-10k", "Acme Corp 10-K 2023", store)

    assert len(chunks) >= 2
    assert all(c.document_id == "acme-2023-10k" for c in chunks)

    stored = store.list_chunks("acme-2023-10k")
    assert stored == chunks  # re-read matches what was ingested, in order
    assert any("AI regulation risk" in c.text for c in stored)
    assert any(c.page == 2 for c in stored)


def test_ingest_pdf_is_idempotent():
    session = _session()
    store = SqlAlchemyDocumentStore(session)

    ingest_pdf(FIXTURE_PDF, "acme-2023-10k", "Acme Corp 10-K 2023", store)
    ingest_pdf(FIXTURE_PDF, "acme-2023-10k", "Acme Corp 10-K 2023", store)

    stored = store.list_chunks("acme-2023-10k")
    assert len(stored) == len(set(c.chunk_id for c in stored))
