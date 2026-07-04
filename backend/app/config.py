"""Application settings. PostgreSQL is the primary store, configured here."""

from __future__ import annotations

from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DECISIONAI_", env_file=".env")

    app_name: str = "DecisionAI"

    # Primary persistence. psycopg (v3) driver.
    database_url: str = (
        "postgresql+psycopg://decisionai:decisionai@localhost:5432/decisionai"
    )

    # Which ReasoningEngine implementation to wire: "scripted" (Phase 1) or "llm".
    reasoning_engine: str = "scripted"

    # LLM engine tuning (only used when reasoning_engine == "llm", ADR-017).
    # Named llm_model, not model_*, to avoid pydantic's protected model_ namespace.
    llm_model: str = "claude-opus-4-8"
    llm_effort: str = "high"  # low | medium | high | xhigh | max
    llm_max_tokens: int = 8000
    # Wall-clock ceiling for one model call. Opus at high/max effort can think
    # for minutes; the SDK default is 10 min — tune per deployment.
    llm_timeout_seconds: float = 600.0
    # Explicit key from .env, so it survives across terminal sessions. None ->
    # the anthropic SDK falls back to its own env-var/profile resolution
    # (ANTHROPIC_API_KEY, ant auth login, etc.) — see llm.py.
    anthropic_api_key: Optional[str] = None

    # Retrieval / ingestion tuning (ADR-017 step 1-2). NOT domain invariants —
    # these are quality knobs. The confidence model's weights, by contrast, are
    # versioned domain constants and deliberately live in domain/, not here.
    retrieval_top_k: int = 5
    chunk_max_chars: int = 1000
    # ADR-021 reasoner-driven follow-up retrieval: how many follow-up queries
    # one investigation may execute (0 disables the round entirely) and the
    # top-K per follow-up query. One round max — bounded by construction.
    retrieval_followup_queries_max: int = 3
    retrieval_followup_top_k: int = 4

    # Which Retriever implementation to wire: "embedding" (semantic, default) or
    # "lexical" (deterministic TF-cosine placeholder). Embeddings fix the
    # paraphrase-instability blocker behind ADR-016; lexical stays available as
    # a zero-dependency fallback. Same swap pattern as reasoning_engine.
    retriever: str = "embedding"
    # Local embedding model (only used when retriever == "embedding"). A hosted
    # embeddings API would be a different Embedder implementation, selected here.
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    # Which confidence model NEW runs use (ADR-018/022). The weights live in
    # domain/; this only selects the version. Old runs keep their stored version
    # — never recomputed. "v4" (ADR-022) adds derivative-source dedup, authority
    # weighting, and monotonic support on top of v3's grouping + cap.
    confidence_model_version: str = "v4"

    # Frontend dev origin for CORS.
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)


settings = Settings()
