"""Guard: operational defaults live in Settings, but pure functions keep taking
them as parameters (so domain/application logic never imports global config).
This test fails loudly if the two sources of truth drift apart.
"""

import inspect

from app.application.retrieval import run_retrieval
from app.config import Settings
from app.infrastructure.ingestion.chunker import DEFAULT_MAX_CHARS
from app.infrastructure.reasoning.llm import (
    DEFAULT_MAX_TOKENS,
    DEFAULT_MODEL,
    DEFAULT_TIMEOUT_SECONDS,
)


def test_code_defaults_match_settings_defaults():
    # _env_file=None: compare against the CLASS defaults, not whatever the
    # local backend/.env happens to override (the test is a drift guard
    # between two places in code, not a check of the operator's tuning).
    s = Settings(_env_file=None)
    assert (
        inspect.signature(run_retrieval).parameters["top_k"].default
        == s.retrieval_top_k
    )
    assert DEFAULT_MAX_CHARS == s.chunk_max_chars
    assert DEFAULT_MODEL == s.llm_model
    assert DEFAULT_MAX_TOKENS == s.llm_max_tokens
    assert DEFAULT_TIMEOUT_SECONDS == s.llm_timeout_seconds
