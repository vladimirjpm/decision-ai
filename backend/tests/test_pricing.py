"""Cost calculator: real per-model rate card (ADR-010). Guards against the
telemetry-lies-$0.00 regression once the LLM engine reports token usage."""

from app.application.telemetry import ModelUsage, RetrievalUsage, UsageReport
from app.infrastructure.pricing import TokenPricingCalculator, ZeroCostCalculator


def _usage(model: str, inp: int, out: int) -> UsageReport:
    return UsageReport(models=(ModelUsage(model_name=model, input_tokens=inp, output_tokens=out, calls=1),))


def test_opus_4_8_priced_from_tokens():
    # 1M input @ $5 + 1M output @ $25 = $30.00
    cost = TokenPricingCalculator().estimate(_usage("claude-opus-4-8", 1_000_000, 1_000_000))
    assert cost.amount == 30.0
    assert cost.currency == "USD"
    assert cost.pricing_table_version == "anthropic-listprice-2026-06-24"
    assert cost.is_estimated is True


def test_realistic_run_is_nonzero():
    # A typical run (few thousand tokens) must not read as $0.00 anymore.
    cost = TokenPricingCalculator().estimate(_usage("claude-opus-4-8", 8000, 400))
    assert cost.amount > 0
    # 8000/1e6*5 + 400/1e6*25 = 0.04 + 0.01 = 0.05
    assert round(cost.amount, 2) == 0.05


def test_unknown_model_contributes_zero_not_crash():
    cost = TokenPricingCalculator().estimate(_usage("some-future-model", 1_000_000, 1_000_000))
    assert cost.amount == 0.0


def test_no_model_usage_is_zero():
    # Scripted engine reports no models -> zero, no crash.
    empty = UsageReport(retrieval=RetrievalUsage(chunks_retrieved=3))
    assert TokenPricingCalculator().estimate(empty).amount == 0.0


def test_zero_calculator_still_zero():
    assert ZeroCostCalculator().estimate(_usage("claude-opus-4-8", 1_000_000, 0)).amount == 0.0
