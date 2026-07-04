"""Cost calculation adapters (ADR-010 #6/#9).

Provider-neutral: turns a provider-neutral ``UsageReport`` into a ``CostEstimate``
via a versioned pricing table. Two implementations:

- ``ZeroCostCalculator`` — the MVP-0 stub (every estimate is $0). Kept for the
  scripted engine and tests that assert on a zero table.
- ``TokenPricingCalculator`` — a real per-model rate card (USD per 1M tokens).
  Used when the LLM engine reports token usage, so telemetry stops reporting
  $0.00 for real runs.

``pricing_table_version`` identifies the rate card so a stored estimate stays
attributable when rates change. The cost is a cached projection, never a billing
fact — always ``is_estimated=True``.
"""

from __future__ import annotations

from app.application.telemetry import CostEstimate, UsageReport

_PER_MILLION = 1_000_000


class ZeroCostCalculator:
    """Implements application.ports.CostCalculator with a zero pricing table."""

    PRICING_TABLE_VERSION = "mvp0-zero"

    def estimate(self, usage: UsageReport) -> CostEstimate:
        return CostEstimate(
            amount=0.0,
            currency="USD",
            pricing_table_version=self.PRICING_TABLE_VERSION,
        )


class TokenPricingCalculator:
    """Rate card keyed by model name (USD per 1M input / output tokens).

    Rates are the published Anthropic list prices (source: claude-api reference,
    cached 2026-06-24). The usage report carries only input/output token counts
    per model, so cache-read/write rates are not modelled here — add them if the
    engine starts reporting cached-token counts. Unknown models contribute 0 (no
    guessed rate) rather than crashing.
    """

    PRICING_TABLE_VERSION = "anthropic-listprice-2026-06-24"

    # model_name -> (input_per_million_usd, output_per_million_usd)
    RATES: dict[str, tuple[float, float]] = {
        "claude-fable-5": (10.00, 50.00),
        "claude-opus-4-8": (5.00, 25.00),
        "claude-opus-4-7": (5.00, 25.00),
        "claude-opus-4-6": (5.00, 25.00),
        "claude-sonnet-5": (3.00, 15.00),
        "claude-sonnet-4-6": (3.00, 15.00),
        "claude-haiku-4-5": (1.00, 5.00),
    }

    def estimate(self, usage: UsageReport) -> CostEstimate:
        amount = 0.0
        for m in usage.models:
            rates = self.RATES.get(m.model_name)
            if rates is None:
                continue
            input_rate, output_rate = rates
            amount += m.input_tokens / _PER_MILLION * input_rate
            amount += m.output_tokens / _PER_MILLION * output_rate
        return CostEstimate(
            amount=round(amount, 6),
            currency="USD",
            pricing_table_version=self.PRICING_TABLE_VERSION,
        )
