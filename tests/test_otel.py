from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from agent_trace.otel import export_trace_to_otel, setup_tracer_provider
from agent_trace.spans import Span, SpanKind, Trace


def test_export_trace_to_otel():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))

    # Isolate provider for this test
    from opentelemetry import trace as otel_trace

    previous = otel_trace.get_tracer_provider()
    otel_trace.set_tracer_provider(provider)
    try:
        root = Span(name="agent", kind=SpanKind.AGENT, start_ms=0, end_ms=100, span_id="r")
        child = Span(
            name="llm",
            kind=SpanKind.LLM,
            start_ms=10,
            end_ms=80,
            span_id="c",
            parent_id="r",
            model="gpt-4o-mini",
            tokens_in=10,
            tokens_out=5,
            cost_usd=0.001,
        )
        export_trace_to_otel(Trace(name="t", spans=[root, child]))
        spans = exporter.get_finished_spans()
        names = sorted(s.name for s in spans)
        assert names == ["agent", "llm"]
        llm = [s for s in spans if s.name == "llm"][0]
        assert llm.attributes["gen_ai.usage.input_tokens"] == 10
        assert llm.attributes["agent_trace.cost_usd"] == 0.001
    finally:
        otel_trace.set_tracer_provider(previous)


def test_setup_tracer_provider_console():
    provider = setup_tracer_provider(service_name="test-svc", console=False)
    assert provider is not None
