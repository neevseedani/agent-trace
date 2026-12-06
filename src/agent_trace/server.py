"""Serve the browser viewer and load traces from disk."""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlparse

from agent_trace.store import load_trace

VIEWER_DIR = Path(__file__).resolve().parents[2] / "viewer"
REPO_ROOT = Path(__file__).resolve().parents[2]


class TraceHandler(BaseHTTPRequestHandler):
    trace_path: Path = REPO_ROOT / "fixtures" / "sample_trace.json"
    traces_dir: Path = REPO_ROOT / "fixtures"

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            self._serve_file(VIEWER_DIR / "index.html")
            return
        if path.startswith("/static/"):
            rel = path[len("/static/") :]
            self._serve_file(VIEWER_DIR / rel)
            return
        if path == "/api/trace":
            qs = parse_qs(parsed.query)
            name = qs.get("name", [None])[0]
            target = self.trace_path
            if name:
                candidate = self.traces_dir / name
                if not candidate.exists():
                    candidate = self.traces_dir / f"{name}.json"
                if candidate.exists():
                    target = candidate
            try:
                trace = load_trace(target)
                payload = json.dumps(trace.to_dict()).encode("utf-8")
                self._send(200, payload, "application/json")
            except Exception as exc:  # noqa: BLE001
                err = json.dumps({"error": str(exc)}).encode("utf-8")
                self._send(500, err, "application/json")
            return
        if path == "/api/traces":
            files = sorted(p.name for p in self.traces_dir.glob("*.json"))
            self._send(200, json.dumps({"traces": files}).encode("utf-8"), "application/json")
            return

        self._send(404, b"not found", "text/plain")

    def _serve_file(self, file_path: Path) -> None:
        if not file_path.exists() or not file_path.is_file():
            self._send(404, b"not found", "text/plain")
            return
        ctype = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
        self._send(200, file_path.read_bytes(), ctype)


def serve(
    host: str = "127.0.0.1",
    port: int = 8765,
    trace: Optional[Path] = None,
    traces_dir: Optional[Path] = None,
) -> None:
    TraceHandler.trace_path = Path(trace) if trace else REPO_ROOT / "fixtures" / "sample_trace.json"
    TraceHandler.traces_dir = Path(traces_dir) if traces_dir else REPO_ROOT / "fixtures"
    httpd = ThreadingHTTPServer((host, port), TraceHandler)
    print(f"agent-trace viewer at http://{host}:{port}/")
    print(f"trace: {TraceHandler.trace_path}")
    httpd.serve_forever()


def main(argv: Optional[list] = None) -> None:
    parser = argparse.ArgumentParser(description="Serve the agent-trace viewer")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--trace", type=Path, default=None, help="Default trace JSON path")
    parser.add_argument(
        "--traces-dir", type=Path, default=None, help="Directory of trace JSON files"
    )
    args = parser.parse_args(argv)
    serve(host=args.host, port=args.port, trace=args.trace, traces_dir=args.traces_dir)


if __name__ == "__main__":
    main()
