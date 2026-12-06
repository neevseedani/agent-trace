"""In-process tracer that records LLM and tool spans."""

from __future__ import annotations

import contextvars
import time
from contextlib import contextmanager
from typing import Any, Dict, Generator, Iterator, List, Optional

from agent_trace.cost import estimate_cost_usd
from agent_trace.spans import Span, SpanKind, Trace

_current_tracer: contextvars.ContextVar[Optional["Tracer"]] = contextvars.ContextVar(
    "agent_trace_tracer", default=None
)
_current_span_id: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "agent_trace_span_id", default=None
)


def get_tracer() -> Optional["Tracer"]:
    return _current_tracer.get()


class Tracer:
    def __init__(self, name: str = "agent-run", metadata: Optional[Dict[str, Any]] = None):
        self.name = name
        self.metadata = metadata or {}
        self.spans: List[Span] = []
        self._token = None
        self._wall_origin = time.perf_counter() * 1000.0

    def now_ms(self) -> float:
        return time.perf_counter() * 1000.0 - self._wall_origin

    def add_span(self, span: Span) -> Span:
        self.spans.append(span)
        return span

    def record_llm(
        self,
        name: str,
        *,
        model: Optional[str] = None,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cache_read_tokens: int = 0,
        cache_write_tokens: int = 0,
        start_ms: Optional[float] = None,
        end_ms: Optional[float] = None,
        parent_id: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
        cost_usd: Optional[float] = None,
    ) -> Span:
        end = end_ms if end_ms is not None else self.now_ms()
        start = start_ms if start_ms is not None else end
        if cost_usd is None:
            cost_usd = estimate_cost_usd(
                model, tokens_in, tokens_out, cache_read_tokens, cache_write_tokens
            )
        span = Span(
            name=name,
            kind=SpanKind.LLM,
            start_ms=start,
            end_ms=end,
            parent_id=parent_id if parent_id is not None else _current_span_id.get(),
            attributes=attributes or {},
            model=model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cache_read_tokens=cache_read_tokens,
            cache_write_tokens=cache_write_tokens,
            cost_usd=cost_usd,
        )
        return self.add_span(span)

    def record_tool(
        self,
        name: str,
        *,
        tool_name: Optional[str] = None,
        start_ms: Optional[float] = None,
        end_ms: Optional[float] = None,
        parent_id: Optional[str] = None,
        success: bool = True,
        error: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> Span:
        end = end_ms if end_ms is not None else self.now_ms()
        start = start_ms if start_ms is not None else end
        span = Span(
            name=name,
            kind=SpanKind.TOOL,
            start_ms=start,
            end_ms=end,
            parent_id=parent_id if parent_id is not None else _current_span_id.get(),
            attributes=attributes or {},
            tool_name=tool_name or name,
            success=success,
            error=error,
        )
        return self.add_span(span)

    @contextmanager
    def span(
        self,
        name: str,
        kind: SpanKind = SpanKind.OTHER,
        **kwargs: Any,
    ) -> Generator[Span, None, None]:
        start = self.now_ms()
        parent = _current_span_id.get()
        span = Span(
            name=name,
            kind=kind,
            start_ms=start,
            end_ms=start,
            parent_id=parent,
            attributes=kwargs.pop("attributes", {}) or {},
            **kwargs,
        )
        token = _current_span_id.set(span.span_id)
        try:
            yield span
        finally:
            span.end_ms = self.now_ms()
            if span.kind == SpanKind.LLM and span.cost_usd == 0.0:
                span.cost_usd = estimate_cost_usd(
                    span.model,
                    span.tokens_in,
                    span.tokens_out,
                    span.cache_read_tokens,
                    span.cache_write_tokens,
                )
            self.add_span(span)
            _current_span_id.reset(token)

    def to_trace(self) -> Trace:
        return Trace(name=self.name, spans=list(self.spans), metadata=dict(self.metadata))


@contextmanager
def trace_context(
    name: str = "agent-run",
    metadata: Optional[Dict[str, Any]] = None,
) -> Iterator[Tracer]:
    tracer = Tracer(name=name, metadata=metadata)
    token = _current_tracer.set(tracer)
    try:
        yield tracer
    finally:
        _current_tracer.reset(token)
