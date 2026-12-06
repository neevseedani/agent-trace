"""OpenAI client wrapper that records LLM spans on the active Tracer."""

from __future__ import annotations

from typing import Any, Optional

from agent_trace.cost import estimate_cost_usd
from agent_trace.tracer import get_tracer


def _usage_tokens(usage: Any) -> tuple:
    if usage is None:
        return 0, 0, 0, 0
    tokens_in = int(getattr(usage, "prompt_tokens", 0) or 0)
    tokens_out = int(getattr(usage, "completion_tokens", 0) or 0)
    details = getattr(usage, "prompt_tokens_details", None)
    cache_read = 0
    if details is not None:
        cache_read = int(getattr(details, "cached_tokens", 0) or 0)
    return tokens_in, tokens_out, cache_read, 0


class TracedOpenAI:
    """Thin wrapper around an OpenAI client. Pass the real client instance."""

    def __init__(self, client: Any):
        self._client = client
        self.chat = _Chat(self)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name)


class _Chat:
    def __init__(self, parent: TracedOpenAI):
        self._parent = parent
        self.completions = _Completions(parent)


class _Completions:
    def __init__(self, parent: TracedOpenAI):
        self._parent = parent

    def create(self, *args: Any, **kwargs: Any) -> Any:
        tracer = get_tracer()
        model = kwargs.get("model")
        start_ms = tracer.now_ms() if tracer else 0.0
        try:
            response = self._parent._client.chat.completions.create(*args, **kwargs)
        except Exception as exc:
            if tracer:
                end_ms = tracer.now_ms()
                tracer.record_llm(
                    name=f"openai.chat:{model or 'unknown'}",
                    model=model,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    attributes={"error": str(exc)},
                )
            raise
        if tracer:
            end_ms = tracer.now_ms()
            tin, tout, cache_r, cache_w = _usage_tokens(getattr(response, "usage", None))
            tracer.record_llm(
                name=f"openai.chat:{model or 'unknown'}",
                model=model,
                tokens_in=tin,
                tokens_out=tout,
                cache_read_tokens=cache_r,
                cache_write_tokens=cache_w,
                start_ms=start_ms,
                end_ms=end_ms,
                cost_usd=estimate_cost_usd(model, tin, tout, cache_r, cache_w),
            )
        return response


def wrap_openai(client: Any) -> TracedOpenAI:
    return TracedOpenAI(client)


def record_openai_response(
    response: Any,
    *,
    model: Optional[str] = None,
    start_ms: float,
    end_ms: float,
    name: Optional[str] = None,
) -> None:
    """Record an already-fetched OpenAI response onto the active tracer."""
    tracer = get_tracer()
    if tracer is None:
        return
    model = model or getattr(response, "model", None)
    tin, tout, cache_r, cache_w = _usage_tokens(getattr(response, "usage", None))
    tracer.record_llm(
        name=name or f"openai.chat:{model or 'unknown'}",
        model=model,
        tokens_in=tin,
        tokens_out=tout,
        cache_read_tokens=cache_r,
        cache_write_tokens=cache_w,
        start_ms=start_ms,
        end_ms=end_ms,
        cost_usd=estimate_cost_usd(model, tin, tout, cache_r, cache_w),
    )
