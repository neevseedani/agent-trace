from pathlib import Path

from agent_trace.spans import SpanKind
from agent_trace.store import load_trace, save_trace
from agent_trace.tracer import get_tracer, trace_context


def test_trace_context_records_nested(tmp_path: Path):
    with trace_context("run", metadata={"a": 1}) as tracer:
        assert get_tracer() is tracer
        with tracer.span("agent", kind=SpanKind.AGENT):
            tracer.record_llm(
                "llm",
                model="gpt-4o-mini",
                tokens_in=100,
                tokens_out=20,
                start_ms=0,
                end_ms=50,
            )
            tracer.record_tool("tool:x", tool_name="x", start_ms=50, end_ms=60)
        trace = tracer.to_trace()
    assert get_tracer() is None
    assert len(trace.spans) == 3
    llm = [s for s in trace.spans if s.kind == SpanKind.LLM][0]
    assert llm.parent_id is not None
    assert llm.cost_usd > 0
    path = save_trace(trace, tmp_path / "t.json")
    loaded = load_trace(path)
    assert loaded.name == "run"
    assert len(loaded.spans) == 3
