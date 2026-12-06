from agent_trace.spans import Span, SpanKind, Trace


def test_span_duration_and_cache_hit():
    s = Span(
        name="llm",
        kind=SpanKind.LLM,
        start_ms=10,
        end_ms=40,
        tokens_in=100,
        cache_read_tokens=50,
    )
    assert s.duration_ms == 30
    assert s.cache_hit is True


def test_critical_path_longest_chain():
    root = Span(name="root", kind=SpanKind.AGENT, start_ms=0, end_ms=100, span_id="r")
    a = Span(
        name="a", kind=SpanKind.LLM, start_ms=0, end_ms=40, span_id="a", parent_id="r"
    )
    b = Span(
        name="b", kind=SpanKind.TOOL, start_ms=40, end_ms=90, span_id="b", parent_id="r"
    )
    c = Span(
        name="c", kind=SpanKind.LLM, start_ms=40, end_ms=55, span_id="c", parent_id="a"
    )
    # Path r->a->c = 100+40+15 = 155; r->b = 100+50 = 150 -> critical is r,a,c
    # Wait: critical_path sums duration of each node on path.
    # r=100, a=40, c=15 => 155; r=100, b=50 => 150
    t = Trace(name="t", spans=[root, a, b, c])
    assert t.critical_path() == ["r", "a", "c"]


def test_trace_totals_roundtrip():
    s = Span(
        name="llm",
        kind=SpanKind.LLM,
        start_ms=0,
        end_ms=10,
        tokens_in=10,
        tokens_out=5,
        cost_usd=0.01,
    )
    t = Trace(name="demo", spans=[s], metadata={"k": 1})
    data = t.to_dict()
    t2 = Trace.from_dict(data)
    assert t2.total_tokens_in() == 10
    assert t2.total_tokens_out() == 5
    assert abs(t2.total_cost_usd() - 0.01) < 1e-9
    assert t2.metadata["k"] == 1
