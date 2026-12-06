from agent_trace.cost import estimate_cost_usd


def test_known_model_cost():
    # claude-3-5-sonnet: $3/M in, $15/M out
    cost = estimate_cost_usd("claude-3-5-sonnet-20241022", tokens_in=1_000_000, tokens_out=0)
    assert abs(cost - 3.0) < 1e-6


def test_cache_read_cheaper_than_input():
    model = "claude-3-5-sonnet-20241022"
    full = estimate_cost_usd(model, tokens_in=100_000, tokens_out=0)
    cached = estimate_cost_usd(
        model, tokens_in=100_000, tokens_out=0, cache_read_tokens=100_000
    )
    assert cached < full


def test_unknown_model_zero():
    assert estimate_cost_usd("totally-unknown-model-xyz", 1000, 1000) == 0.0
