"""HTTP-level test for POST /api/documents (ADR-017 step 1 upload endpoint).

Real FastAPI app + TestClient, with get_session overridden to a fresh SQLite
in-memory DB per test — no Postgres needed.
"""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_session
from app.infrastructure.db import models  # noqa: F401 (register models on Base)
from app.infrastructure.db.base import Base
from app.main import app

FIXTURE_PDF = Path(__file__).parent / "fixtures" / "sample.pdf"


def _override_get_session():
    # TestClient runs sync endpoints in a threadpool; a plain SQLite in-memory
    # engine is per-connection, so a second thread sees an empty DB. StaticPool
    # + check_same_thread=False keeps one shared connection across threads.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()

    def _get_session():
        yield session

    return _get_session


def _client() -> TestClient:
    app.dependency_overrides[get_session] = _override_get_session()
    client = TestClient(app)
    return client


def test_upload_pdf_ingests_and_returns_chunk_count():
    client = _client()
    try:
        with open(FIXTURE_PDF, "rb") as f:
            response = client.post(
                "/api/documents",
                files={"file": ("acme-10k.pdf", f, "application/pdf")},
                data={"title": "Acme Corp 10-K 2023"},
            )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["title"] == "Acme Corp 10-K 2023"
        assert body["chunk_count"] >= 2
        assert body["document_id"].startswith("acme-10k-")
    finally:
        app.dependency_overrides.clear()


def test_upload_rejects_non_pdf():
    client = _client()
    try:
        response = client.post(
            "/api/documents",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        )
        assert response.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_list_documents_after_upload():
    client = _client()
    try:
        with open(FIXTURE_PDF, "rb") as f:
            client.post(
                "/api/documents",
                files={"file": ("acme-10k.pdf", f, "application/pdf")},
            )
        response = client.get("/api/documents")
        assert response.status_code == 200
        docs = response.json()
        assert len(docs) == 1
        assert docs[0]["chunk_count"] >= 2
    finally:
        app.dependency_overrides.clear()


def test_list_documents_empty_corpus():
    client = _client()
    try:
        response = client.get("/api/documents")
        assert response.status_code == 200
        assert response.json() == []
    finally:
        app.dependency_overrides.clear()
