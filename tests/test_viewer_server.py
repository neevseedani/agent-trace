import json
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

from agent_trace.server import TraceHandler, serve
from agent_trace.spans import Span, SpanKind, Trace
from agent_trace.store import save_trace


@pytest.fixture()
def server(tmp_path: Path):
    trace = Trace(
        name="fixture",
        spans=[
            Span(name="root", kind=SpanKind.AGENT, start_ms=0, end_ms=10, span_id="r"),
            Span(
                name="llm",
                kind=SpanKind.LLM,
                start_ms=1,
                end_ms=9,
                span_id="l",
                parent_id="r",
                tokens_in=1,
                tokens_out=2,
                cost_usd=0.01,
            ),
        ],
        metadata={"task_success": True},
    )
    path = save_trace(trace, tmp_path / "sample_trace.json")
    TraceHandler.trace_path = path
    TraceHandler.traces_dir = tmp_path

    # Bind ephemeral port
    from http.server import ThreadingHTTPServer

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), TraceHandler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield port
    httpd.shutdown()


def test_api_trace_and_static(server):
    port = server
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", "/api/trace")
    res = conn.getresponse()
    body = json.loads(res.read().decode("utf-8"))
    assert res.status == 200
    assert body["name"] == "fixture"
    assert body["critical_path"]

    conn.request("GET", "/api/traces")
    res = conn.getresponse()
    listing = json.loads(res.read().decode("utf-8"))
    assert "sample_trace.json" in listing["traces"]

    conn.request("GET", "/")
    res = conn.getresponse()
    html = res.read().decode("utf-8")
    assert res.status == 200
    assert "agent-trace" in html
    conn.close()


def test_serve_entrypoint_exists():
    assert callable(serve)
