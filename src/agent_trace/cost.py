"""Token cost estimates for common models (USD per million tokens)."""

from __future__ import annotations

from typing import Optional, Tuple

# (input_per_mtok, output_per_mtok, cache_read_per_mtok, cache_write_per_mtok)
# Prices are approximate public list prices; update as providers change them.
MODEL_PRICES = {
    "gpt-4o": (2.50, 10.00, 1.25, 2.50),
    "gpt-4o-mini": (0.15, 0.60, 0.075, 0.15),
    "gpt-4.1": (2.00, 8.00, 0.50, 2.00),
    "gpt-4.1-mini": (0.40, 1.60, 0.10, 0.40),
    "o3-mini": (1.10, 4.40, 0.55, 1.10),
    "claude-3-5-sonnet-20241022": (3.00, 15.00, 0.30, 3.75),
    "claude-3-5-sonnet-latest": (3.00, 15.00, 0.30, 3.75),
    "claude-sonnet-4-20250514": (3.00, 15.00, 0.30, 3.75),
    "claude-3-5-haiku-20241022": (0.80, 4.00, 0.08, 1.00),
    "claude-3-haiku-20240307": (0.25, 1.25, 0.03, 0.30),
}


def resolve_prices(model: Optional[str]) -> Tuple[float, float, float, float]:
    if not model:
        return (0.0, 0.0, 0.0, 0.0)
    if model in MODEL_PRICES:
        return MODEL_PRICES[model]
    # Fuzzy match on prefix
    for key, prices in MODEL_PRICES.items():
        if model.startswith(key) or key.startswith(model):
            return prices
    # Unknown model: zero cost rather than inventing numbers
    return (0.0, 0.0, 0.0, 0.0)


def estimate_cost_usd(
    model: Optional[str],
    tokens_in: int = 0,
    tokens_out: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> float:
    """Estimate USD cost. Cache-read tokens replace billed input when provided."""
    inp, out, cache_r, cache_w = resolve_prices(model)
    # Non-cached input = tokens_in - cache_read (clamped)
    billed_in = max(0, tokens_in - cache_read_tokens)
    cost = (
        billed_in * inp
        + tokens_out * out
        + cache_read_tokens * cache_r
        + cache_write_tokens * cache_w
    ) / 1_000_000.0
    return round(cost, 8)
