"""FastAPI application entrypoint."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import settings
from app.infrastructure.db.session import SessionLocal
from app.infrastructure.seed import seed_evidence_sources

app = FastAPI(title=settings.app_name)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.on_event("startup")
def _seed() -> None:
    """Seed the evidence catalog. Assumes migrations have already run."""
    session = SessionLocal()
    try:
        seed_evidence_sources(session)
    except Exception:
        # Tables may not exist yet (run `alembic upgrade head` first). Don't
        # crash the app on boot in that case.
        session.rollback()
    finally:
        session.close()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
