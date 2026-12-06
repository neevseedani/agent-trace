"""OpenTelemetry exporter for agent-trace spans."""

from __future__ import annotations

from typing import Optional

from opentelemetry import trace as otel_trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
    SpanExporter,
)
from opentelemetry.trace import SpanKind as OTelSpanKind
from opentelemetry.trace import Status, StatusCode

from agent_trace.spans import Span, SpanKind, Trace

_KIND_MAP = {
    SpanKind.LLM: OTelSpanKind.CLIENT,
    SpanKind.TOOL: OTelSpanKind.INTERNAL,
    SpanKind.AGENT: OTelSpanKind.INTERNAL,
    SpanKind.OTHER: OTelSpanKind.INTERNAL,
}


def setup_tracer_provider(
    service_name: str = "agent-trace",
    exporter: Optional[SpanExporter] = None,
    console: bool = False,
) -> TracerProvider:
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    if exporter is not None:
        provider.add_span_processor(BatchSpanProcessor(exporter))
    if console:
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    otel_trace.set_tracer_provider(provider)
    return provider


def export_trace_to_otel(trace: Trace, tracer_name: str = "agent-trace") -> None:
    """Export a completed Trace into the current OTel TracerProvider as nested spans."""
    tracer = otel_trace.get_tracer(tracer_name)
    by_parent = {}
    for span in trace.spans:
        by_parent.setdefault(span.parent_id, []).append(span)

    # Sort siblings by start time for stable export
    for kids in by_parent.values():
        kids.sort(key=lambda s: s.start_ms)

    def emit(span: Span, parent_ctx=None) -> None:
        start_ns = int(span.start_ms * 1_000_000)
        end_ns = int(span.end_ms * 1_000_000)
        with tracer.start_as_current_span(
            span.name,
            context=parent_ctx,
            kind=_KIND_MAP.get(span.kind, OTelSpanKind.INTERNAL),
            start_time=start_ns,
            end_on_exit=False,
        ) as otel_span:
            otel_span.set_attribute("agent_trace.span_id", span.span_id)
            otel_span.set_attribute("agent_trace.kind", span.kind.value)
            if span.model:
                otel_span.set_attribute("gen_ai.request.model", span.model)
            if span.kind == SpanKind.LLM:
                otel_span.set_attribute("gen_ai.usage.input_tokens", span.tokens_in)
                otel_span.set_attribute("gen_ai.usage.output_tokens", span.tokens_out)
                otel_span.set_attribute(
                    "agent_trace.cache_read_tokens", span.cache_read_tokens
                )
                otel_span.set_attribute(
                    "agent_trace.cache_write_tokens", span.cache_write_tokens
                )
                otel_span.set_attribute("agent_trace.cost_usd", span.cost_usd)
                otel_span.set_attribute("agent_trace.cache_hit", span.cache_hit)
            if span.tool_name:
                otel_span.set_attribute("agent_trace.tool_name", span.tool_name)
            if span.success is False:
                otel_span.set_status(Status(StatusCode.ERROR, span.error or "tool failed"))
            for key, value in span.attributes.items():
                if isinstance(value, (str, int, float, bool)):
                    otel_span.set_attribute(f"agent_trace.attr.{key}", value)
            from opentelemetry.trace import set_span_in_context

            child_ctx = set_span_in_context(otel_span)
            for child in by_parent.get(span.span_id, []):
                emit(child, parent_ctx=child_ctx)
            otel_span.end(end_time=end_ns)

    roots = by_parent.get(None, [])
    known_ids = {s.span_id for s in trace.spans}
    for span in trace.spans:
        if span.parent_id is not None and span.parent_id not in known_ids:
            roots.append(span)
    if not roots and trace.spans:
        roots = list(trace.spans)
    for root in sorted(roots, key=lambda s: s.start_ms):
        emit(root)
