"""Case-study tests: fixtures first; simulated agent is smoke-only and fast."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from agent_trace.report import comparison_table, summarize_trace
from agent_trace.store import load_trace
from case_study.agent import VARIANTS, run_simulated_agent
from case_study.workspace import materialize

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_fixtures_load_and_report():
    files = sorted(FIXTURES.glob("case_study_*.json"))
    assert files, "run scripts/generate_fixtures.py first"
    rows = [summarize_trace(p) for p in files]
    table = comparison_table(rows)
    assert "variant" in table
    assert "duration_ms" in table
    for p in files:
        t = load_trace(p)
        assert t.critical_path()
        assert t.metadata.get("task_success") is True


def test_sample_trace_has_critical_path():
    t = load_trace(FIXTURES / "sample_trace.json")
    assert t.llm_spans()
    assert t.tool_spans()
    assert t.critical_path()


def test_workspace_bug_then_fix(tmp_path: Path):
    materialize(tmp_path, fixed=False)
    bad = subprocess.run(
        ["python3", "test_search.py"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert bad.returncode != 0
    materialize(tmp_path, fixed=True)
    good = subprocess.run(
        ["python3", "test_search.py"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert good.returncode == 0


@pytest.mark.skipif(
    os.environ.get("AGENT_TRACE_SKIP_SIM", "0") == "1",
    reason="skip simulated agent under high machine load",
)
def test_simulated_baseline_smoke(tmp_path: Path):
    """One fast simulated run (no wall-clock LLM sleep by default)."""
    materialize(tmp_path, fixed=False)
    trace = run_simulated_agent(tmp_path, VARIANTS["baseline"]).to_trace()
    assert trace.metadata["task_success"] is True
    assert len(trace.llm_spans()) >= 3
    assert len(trace.tool_spans()) >= 3
