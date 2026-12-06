"""Anthropic client wrapper that records LLM spans on the active Tracer."""

from __future__ import annotations

from typing import Any, Optional

from agent_trace.cost import estimate_cost_usd
from agent_trace.tracer import get_tracer


def _usage_tokens(usage: Any) -> tuple:
    if usage is None:
        return 0, 0, 0, 0
    tokens_in = int(getattr(usage, "input_tokens", 0) or 0)
    tokens_out = int(getattr(usage, "output_tokens", 0) or 0)
    cache_read = int(getattr(usage, "cache_read_input_tokens", 0) or 0)
    cache_write = int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
    return tokens_in, tokens_out, cache_read, cache_write


class TracedAnthropic:
    """Thin wrapper around an Anthropic client. Pass the real client instance."""

    def __init__(self, client: Any):
        self._client = client
        self.messages = _Messages(self)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name)


class _Messages:
    def __init__(self, parent: TracedAnthropic):
        self._parent = parent

    def create(self, *args: Any, **kwargs: Any) -> Any:
        tracer = get_tracer()
        model = kwargs.get("model")
        start_ms = tracer.now_ms() if tracer else 0.0
        try:
            response = self._parent._client.messages.create(*args, **kwargs)
        except Exception as exc:
            if tracer:
                end_ms = tracer.now_ms()
                tracer.record_llm(
                    name=f"anthropic.messages:{model or 'unknown'}",
                    model=model,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    attributes={"error": str(exc)},
                )
            raise
        if tracer:
            end_ms = tracer.now_ms()
            tin, tout, cache_r, cache_w = _usage_tokens(getattr(response, "usage", None))
            # Anthropic reports input_tokens as non-cached; total in ≈ input + cache
            total_in = tin + cache_r + cache_w
            tracer.record_llm(
                name=f"anthropic.messages:{model or 'unknown'}",
                model=model,
                tokens_in=total_in,
                tokens_out=tout,
                cache_read_tokens=cache_r,
                cache_write_tokens=cache_w,
                start_ms=start_ms,
                end_ms=end_ms,
                cost_usd=estimate_cost_usd(model, total_in, tout, cache_r, cache_w),
            )
        return response


def wrap_anthropic(client: Any) -> TracedAnthropic:
    return TracedAnthropic(client)


def record_anthropic_response(
    response: Any,
    *,
    model: Optional[str] = None,
    start_ms: float,
    end_ms: float,
    name: Optional[str] = None,
) -> None:
    tracer = get_tracer()
    if tracer is None:
        return
    model = model or getattr(response, "model", None)
    tin, tout, cache_r, cache_w = _usage_tokens(getattr(response, "usage", None))
    total_in = tin + cache_r + cache_w
    tracer.record_llm(
        name=name or f"anthropic.messages:{model or 'unknown'}",
        model=model,
        tokens_in=total_in,
        tokens_out=tout,
        cache_read_tokens=cache_r,
        cache_write_tokens=cache_w,
        start_ms=start_ms,
        end_ms=end_ms,
        cost_usd=estimate_cost_usd(model, total_in, tout, cache_r, cache_w),
    )
