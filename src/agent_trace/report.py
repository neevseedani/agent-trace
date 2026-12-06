"""Build case-study comparison tables from saved traces."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from agent_trace.store import load_trace


def summarize_trace(path: Path) -> Dict[str, Any]:
    trace = load_trace(path)
    meta = trace.metadata or {}
    return {
        "name": trace.name,
        "file": path.name,
        "duration_ms": round(trace.duration_ms, 1),
        "tokens_in": trace.total_tokens_in(),
        "tokens_out": trace.total_tokens_out(),
        "cost_usd": round(trace.total_cost_usd(), 6),
        "llm_calls": len(trace.llm_spans()),
        "tool_calls": len(trace.tool_spans()),
        "cache_read_tokens": sum(s.cache_read_tokens for s in trace.spans),
        "task_success": meta.get("task_success"),
        "variant": meta.get("variant", path.stem),
    }


def comparison_table(rows: List[Dict[str, Any]]) -> str:
    headers = [
        "variant",
        "duration_ms",
        "tokens_in",
        "tokens_out",
        "cost_usd",
        "llm_calls",
        "tool_calls",
        "cache_read_tokens",
        "task_success",
    ]
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        cells = []
        for h in headers:
            val = row.get(h)
            if h == "cost_usd" and isinstance(val, float):
                cells.append(f"{val:.4f}")
            elif val is None:
                cells.append("-")
            else:
                cells.append(str(val))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main(argv: Optional[list] = None) -> None:
    parser = argparse.ArgumentParser(description="Compare case-study traces")
    parser.add_argument(
        "traces",
        nargs="+",
        type=Path,
        help="Trace JSON files to summarize",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of markdown")
    args = parser.parse_args(argv)
    rows = [summarize_trace(p) for p in args.traces]
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        print(comparison_table(rows))


if __name__ == "__main__":
    main()
