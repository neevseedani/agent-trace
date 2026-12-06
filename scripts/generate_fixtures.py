#!/usr/bin/env python3
"""Generate realistic fixture traces for viewer + case study (no API calls)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agent_trace.cost import estimate_cost_usd  # noqa: E402
from agent_trace.spans import Span, SpanKind, Trace  # noqa: E402
from agent_trace.store import save_trace  # noqa: E402

MODEL = "claude-3-5-sonnet-20241022"
OUT = ROOT / "fixtures"


def llm(
    name: str,
    start: float,
    duration: float,
    parent: str,
    tokens_in: int,
    tokens_out: int,
    cache_read: int = 0,
    cache_write: int = 0,
    span_id: str | None = None,
) -> Span:
    cost = estimate_cost_usd(MODEL, tokens_in, tokens_out, cache_read, cache_write)
    return Span(
        name=name,
        kind=SpanKind.LLM,
        start_ms=start,
        end_ms=start + duration,
        span_id=span_id or name.replace(":", "_").replace(".", "_")[:16],
        parent_id=parent,
        model=MODEL,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
        cost_usd=cost,
    )


def tool(
    name: str,
    start: float,
    duration: float,
    parent: str,
    tool_name: str,
    span_id: str | None = None,
) -> Span:
    return Span(
        name=name,
        kind=SpanKind.TOOL,
        start_ms=start,
        end_ms=start + duration,
        span_id=span_id or name.replace(":", "_")[:16],
        parent_id=parent,
        tool_name=tool_name,
        success=True,
    )


def agent_root(name: str, start: float, end: float, span_id: str = "root") -> Span:
    return Span(
        name=name,
        kind=SpanKind.AGENT,
        start_ms=start,
        end_ms=end,
        span_id=span_id,
        parent_id=None,
    )


def baseline() -> Trace:
    """Sequential coding agent: plan -> read files one by one -> edit -> verify."""
    # Wall clock roughly 18.4s of sequential LLM + tool work
    root = agent_root("coding-agent:fix-bug", 0, 18420)
    spans = [root]
    # Turn 1: plan
    spans.append(llm("llm:plan", 20, 2100, "root", 4200, 380, cache_write=3500, span_id="llm1"))
    spans.append(tool("tool:list_dir", 2150, 40, "root", "list_dir", "t1"))
    # Turn 2: read file A
    spans.append(llm("llm:decide-read", 2220, 1800, "root", 5100, 120, span_id="llm2"))
    spans.append(tool("tool:read_a", 4050, 55, "root", "read_file", "t2"))
    # Turn 3: read file B
    spans.append(llm("llm:decide-read2", 4130, 1900, "root", 6200, 110, span_id="llm3"))
    spans.append(tool("tool:read_b", 6060, 60, "root", "read_file", "t3"))
    # Turn 4: read tests
    spans.append(llm("llm:decide-read3", 6150, 2000, "root", 7400, 100, span_id="llm4"))
    spans.append(tool("tool:read_test", 8180, 50, "root", "read_file", "t4"))
    # Turn 5: apply fix
    spans.append(llm("llm:write-fix", 8260, 3200, "root", 8600, 520, span_id="llm5"))
    spans.append(tool("tool:edit", 11490, 80, "root", "edit_file", "t5"))
    # Turn 6: run tests
    spans.append(llm("llm:verify", 11600, 2400, "root", 9100, 90, span_id="llm6"))
    spans.append(tool("tool:pytest", 14020, 4200, "root", "run_tests", "t6"))
    # Turn 7: conclude
    spans.append(llm("llm:conclude", 18250, 150, "root", 9400, 40, span_id="llm7"))
    return Trace(
        name="case-study-baseline",
        spans=spans,
        trace_id="fixture-baseline-001",
        metadata={
            "variant": "baseline",
            "task": "fix off-by-one in binary search",
            "task_success": True,
            "source": "fixture",
            "note": "Synthetic timings modeled on a sequential tool-using coding agent.",
        },
    )


def with_caching() -> Trace:
    """Same shape as baseline but later turns hit prompt cache."""
    root = agent_root("coding-agent:fix-bug", 0, 15280)
    spans = [root]
    spans.append(llm("llm:plan", 20, 2100, "root", 4200, 380, cache_write=3500, span_id="llm1"))
    spans.append(tool("tool:list_dir", 2150, 40, "root", "list_dir", "t1"))
    # Cached system+tools prefix on subsequent calls
    spans.append(
        llm("llm:decide-read", 2220, 1200, "root", 5100, 120, cache_read=3500, span_id="llm2")
    )
    spans.append(tool("tool:read_a", 3450, 55, "root", "read_file", "t2"))
    spans.append(
        llm("llm:decide-read2", 3530, 1250, "root", 6200, 110, cache_read=3500, span_id="llm3")
    )
    spans.append(tool("tool:read_b", 4810, 60, "root", "read_file", "t3"))
    spans.append(
        llm("llm:decide-read3", 4900, 1300, "root", 7400, 100, cache_read=3500, span_id="llm4")
    )
    spans.append(tool("tool:read_test", 6230, 50, "root", "read_file", "t4"))
    spans.append(
        llm("llm:write-fix", 6310, 2400, "root", 8600, 520, cache_read=3500, span_id="llm5")
    )
    spans.append(tool("tool:edit", 8740, 80, "root", "edit_file", "t5"))
    spans.append(
        llm("llm:verify", 8850, 1800, "root", 9100, 90, cache_read=3500, span_id="llm6")
    )
    spans.append(tool("tool:pytest", 10680, 4200, "root", "run_tests", "t6"))
    spans.append(
        llm("llm:conclude", 14900, 120, "root", 9400, 40, cache_read=3500, span_id="llm7")
    )
    return Trace(
        name="case-study-caching",
        spans=spans,
        trace_id="fixture-caching-001",
        metadata={
            "variant": "prompt_caching",
            "task": "fix off-by-one in binary search",
            "task_success": True,
            "source": "fixture",
            "note": "Same tool sequence; prompt cache hits on turns 2-7.",
        },
    )


def with_parallel() -> Trace:
    """Caching + parallel reads of A/B/tests in one turn."""
    root = agent_root("coding-agent:fix-bug", 0, 11140)
    spans = [root]
    spans.append(llm("llm:plan", 20, 2100, "root", 4200, 380, cache_write=3500, span_id="llm1"))
    spans.append(tool("tool:list_dir", 2150, 40, "root", "list_dir", "t1"))
    # One decide turn that requests three parallel reads
    spans.append(
        llm("llm:decide-reads", 2220, 1300, "root", 5100, 180, cache_read=3500, span_id="llm2")
    )
    # Parallel tools overlap
    spans.append(tool("tool:read_a", 3550, 55, "root", "read_file", "t2"))
    spans.append(tool("tool:read_b", 3555, 60, "root", "read_file", "t3"))
    spans.append(tool("tool:read_test", 3560, 50, "root", "read_file", "t4"))
    spans.append(
        llm("llm:write-fix", 3650, 2500, "root", 7800, 520, cache_read=3500, span_id="llm5")
    )
    spans.append(tool("tool:edit", 6180, 80, "root", "edit_file", "t5"))
    spans.append(
        llm("llm:verify", 6290, 1700, "root", 8200, 90, cache_read=3500, span_id="llm6")
    )
    spans.append(tool("tool:pytest", 8020, 2900, "root", "run_tests", "t6"))
    spans.append(
        llm("llm:conclude", 10950, 120, "root", 8500, 40, cache_read=3500, span_id="llm7")
    )
    return Trace(
        name="case-study-parallel",
        spans=spans,
        trace_id="fixture-parallel-001",
        metadata={
            "variant": "caching+parallel_tools",
            "task": "fix off-by-one in binary search",
            "task_success": True,
            "source": "fixture",
            "note": "Three file reads issued in parallel after one LLM turn.",
        },
    )


def with_pruning() -> Trace:
    """Caching + parallel + prune stale tool outputs from context."""
    root = agent_root("coding-agent:fix-bug", 0, 9780)
    spans = [root]
    spans.append(llm("llm:plan", 20, 1900, "root", 3200, 320, cache_write=2800, span_id="llm1"))
    spans.append(tool("tool:list_dir", 1950, 40, "root", "list_dir", "t1"))
    spans.append(
        llm("llm:decide-reads", 2020, 1100, "root", 3800, 160, cache_read=2800, span_id="llm2")
    )
    spans.append(tool("tool:read_a", 3150, 55, "root", "read_file", "t2"))
    spans.append(tool("tool:read_b", 3155, 60, "root", "read_file", "t3"))
    spans.append(tool("tool:read_test", 3160, 50, "root", "read_file", "t4"))
    # Lower tokens_in after pruning list_dir + intermediate chatter
    spans.append(
        llm("llm:write-fix", 3250, 2200, "root", 5400, 480, cache_read=2800, span_id="llm5")
    )
    spans.append(tool("tool:edit", 5480, 80, "root", "edit_file", "t5"))
    spans.append(
        llm("llm:verify", 5590, 1500, "root", 5600, 80, cache_read=2800, span_id="llm6")
    )
    spans.append(tool("tool:pytest", 7120, 2400, "root", "run_tests", "t6"))
    spans.append(
        llm("llm:conclude", 9550, 100, "root", 5800, 35, cache_read=2800, span_id="llm7")
    )
    return Trace(
        name="case-study-pruned",
        spans=spans,
        trace_id="fixture-pruned-001",
        metadata={
            "variant": "caching+parallel+prune",
            "task": "fix off-by-one in binary search",
            "task_success": True,
            "source": "fixture",
            "note": "Drop list_dir and intermediate tool dumps once files are loaded.",
        },
    )


def sample() -> Trace:
    """Smaller sample for default viewer load."""
    t = with_pruning()
    t.name = "sample-coding-agent"
    t.trace_id = "fixture-sample-001"
    t.metadata = {
        "variant": "demo",
        "task": "fix off-by-one in binary search",
        "task_success": True,
        "source": "fixture",
    }
    return t


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    mapping = {
        "sample_trace.json": sample(),
        "case_study_baseline.json": baseline(),
        "case_study_caching.json": with_caching(),
        "case_study_parallel.json": with_parallel(),
        "case_study_pruned.json": with_pruning(),
    }
    for name, trace in mapping.items():
        path = save_trace(trace, OUT / name)
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
