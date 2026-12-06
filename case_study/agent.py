"""Deterministic coding-agent simulator for case-study traces (no paid API).

Mirrors the shape of a tool-using coding agent. Variants apply prompt caching,
parallel tool calls, and context pruning. Live LLM mode is gated separately.
"""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict

from agent_trace.cost import estimate_cost_usd
from agent_trace.spans import SpanKind
from agent_trace.tracer import Tracer, trace_context

MODEL = "claude-3-5-sonnet-20241022"
# Default 0: no wall-clock sleep (synthetic span durations). Set >0 for demos only.
_LATENCY_SCALE = float(os.environ.get("AGENT_TRACE_LATENCY_SCALE", "0"))


@dataclass
class VariantConfig:
    name: str
    prompt_caching: bool = False
    parallel_tools: bool = False
    prune_context: bool = False


VARIANTS = {
    "baseline": VariantConfig("baseline"),
    "prompt_caching": VariantConfig("prompt_caching", prompt_caching=True),
    "caching+parallel_tools": VariantConfig(
        "caching+parallel_tools", prompt_caching=True, parallel_tools=True
    ),
    "caching+parallel+prune": VariantConfig(
        "caching+parallel+prune",
        prompt_caching=True,
        parallel_tools=True,
        prune_context=True,
    ),
}


class LocalTools:
    def __init__(self, workspace: Path):
        self.workspace = workspace

    def list_dir(self) -> str:
        names = sorted(p.name for p in self.workspace.iterdir())
        return "\n".join(names)

    def read_file(self, rel: str) -> str:
        return (self.workspace / rel).read_text(encoding="utf-8")

    def edit_file(self, rel: str, content: str) -> str:
        (self.workspace / rel).write_text(content, encoding="utf-8")
        return f"wrote {rel} ({len(content)} bytes)"

    def run_tests(self) -> str:
        proc = subprocess.run(
            ["python3", "test_search.py"],
            cwd=str(self.workspace),
            capture_output=True,
            text=True,
            timeout=30,
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        return f"exit={proc.returncode}\n{out}"


class _Clock:
    """Monotonic virtual clock so spans stay ordered without wall-clock sleeps."""

    def __init__(self) -> None:
        self.ms = 0.0

    def advance(self, amount: float) -> tuple:
        start = self.ms
        if _LATENCY_SCALE > 0:
            time.sleep(max(0.0, amount) * _LATENCY_SCALE / 1000.0)
        self.ms = start + amount
        return start, self.ms


def _simulate_llm(
    tracer: Tracer,
    clock: _Clock,
    name: str,
    *,
    tokens_in: int,
    tokens_out: int,
    cache_read: int,
    cache_write: int,
    latency_ms: float,
) -> None:
    start, end = clock.advance(latency_ms)
    cost = estimate_cost_usd(MODEL, tokens_in, tokens_out, cache_read, cache_write)
    tracer.record_llm(
        name=name,
        model=MODEL,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
        start_ms=start,
        end_ms=end,
        cost_usd=cost,
    )


def _run_tool(
    tracer: Tracer,
    clock: _Clock,
    tools: LocalTools,
    name: str,
    fn: Callable[[], str],
    duration_ms: float = 40.0,
) -> str:
    start = clock.ms
    try:
        result = fn()
        ok = True
        err = None
    except Exception as exc:  # noqa: BLE001
        result = str(exc)
        ok = False
        err = str(exc)
    _, end = clock.advance(duration_ms)
    tracer.record_tool(
        name=name,
        tool_name=name.split(":", 1)[-1],
        start_ms=start,
        end_ms=end,
        success=ok,
        error=err,
        attributes={"preview": result[:200]},
    )
    return result


FIXED = '''\
def binary_search(arr, target):
    """Return index of target in sorted arr, or -1."""
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid] == target:
            return mid
        if arr[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1
'''


def run_simulated_agent(workspace: Path, variant: VariantConfig) -> Tracer:
    """Run a timed, instrumented agent simulation against the workspace."""
    tools = LocalTools(workspace)
    clock = _Clock()
    cache_prefix = 2800 if variant.prune_context else 3500
    base_sys = 2800 if variant.prune_context else 3500

    with trace_context(
        name=f"coding-agent:{variant.name}",
        metadata={
            "variant": variant.name,
            "task": "fix off-by-one in binary search",
            "source": "simulated",
        },
    ) as tracer:
        with tracer.span("coding-agent", kind=SpanKind.AGENT) as root:
            _simulate_llm(
                tracer,
                clock,
                "llm:plan",
                tokens_in=base_sys + 400,
                tokens_out=320 if variant.prune_context else 380,
                cache_read=0,
                cache_write=cache_prefix if variant.prompt_caching else 0,
                latency_ms=1900 if variant.prune_context else 2100,
            )
            listing = _run_tool(tracer, clock, tools, "tool:list_dir", tools.list_dir, 40)

            def cache_r() -> int:
                return cache_prefix if variant.prompt_caching else 0

            if variant.parallel_tools:
                _simulate_llm(
                    tracer,
                    clock,
                    "llm:decide-reads",
                    tokens_in=base_sys + 1000,
                    tokens_out=160,
                    cache_read=cache_r(),
                    cache_write=0,
                    latency_ms=1100,
                )
                # Overlapping tool spans (parallel reads).
                t0 = clock.ms
                a = tools.read_file("search.py")
                b = tools.read_file("README.md")
                c = tools.read_file("test_search.py")
                for name, content, dur in (
                    ("tool:read_a", a, 55),
                    ("tool:read_b", b, 60),
                    ("tool:read_test", c, 50),
                ):
                    tracer.record_tool(
                        name=name,
                        tool_name="read_file",
                        start_ms=t0,
                        end_ms=t0 + dur,
                        success=True,
                        attributes={"preview": content[:200]},
                    )
                clock.ms = t0 + 60
                context_blobs = [a, b, c]
            else:
                files = ["search.py", "README.md", "test_search.py"]
                context_blobs = []
                for i, rel in enumerate(files, start=1):
                    tin = base_sys + 900 + i * 400
                    if variant.prune_context:
                        tin = base_sys + 600 + i * 200
                    _simulate_llm(
                        tracer,
                        clock,
                        f"llm:decide-read{i if i > 1 else ''}",
                        tokens_in=tin,
                        tokens_out=110,
                        cache_read=cache_r(),
                        cache_write=0,
                        latency_ms=1800,
                    )
                    tool_name = f"tool:read_{rel.split('.')[0]}"
                    content = _run_tool(
                        tracer,
                        clock,
                        tools,
                        tool_name,
                        lambda r=rel: tools.read_file(r),
                        55,
                    )
                    context_blobs.append(content)

            kept = context_blobs if variant.prune_context else [listing] + context_blobs
            ctx_chars = sum(len(x) for x in kept)
            write_in = base_sys + max(800, ctx_chars // 4)
            if variant.prune_context:
                write_in = base_sys + 2600

            _simulate_llm(
                tracer,
                clock,
                "llm:write-fix",
                tokens_in=write_in,
                tokens_out=480 if variant.prune_context else 520,
                cache_read=cache_r(),
                cache_write=0,
                latency_ms=2200,
            )
            _run_tool(
                tracer,
                clock,
                tools,
                "tool:edit",
                lambda: tools.edit_file("search.py", FIXED),
                80,
            )

            verify_in = base_sys + (2800 if variant.prune_context else 5600)
            _simulate_llm(
                tracer,
                clock,
                "llm:verify",
                tokens_in=verify_in,
                tokens_out=80,
                cache_read=cache_r(),
                cache_write=0,
                latency_ms=1500,
            )
            test_out = _run_tool(
                tracer, clock, tools, "tool:pytest", tools.run_tests, 400
            )
            success = "exit=0" in test_out

            _simulate_llm(
                tracer,
                clock,
                "llm:conclude",
                tokens_in=base_sys + (3000 if variant.prune_context else 5900),
                tokens_out=35,
                cache_read=cache_r(),
                cache_write=0,
                latency_ms=100,
            )
            tracer.metadata["task_success"] = success
            root.attributes["task_success"] = success
            root_id = root.span_id

        # span() ends with wall clock; rewrite root to the virtual timeline.
        for span in tracer.spans:
            if span.span_id == root_id:
                span.start_ms = 0.0
                span.end_ms = clock.ms
                break
        return tracer


def run_live_agent(
    workspace: Path,
    variant: VariantConfig,
    provider: str = "anthropic",
) -> Tracer:
    """Live LLM agent. Requires API keys in the environment. Ask owner before spending."""
    raise NotImplementedError(
        "Live API case study is gated. Set keys and get owner approval; "
        "see case_study/live_agent.py once spend is approved."
    )


def available_variants() -> Dict[str, VariantConfig]:
    return dict(VARIANTS)
