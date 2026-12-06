#!/usr/bin/env python3
"""Run case-study variants and write traces + comparison table."""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from agent_trace.report import comparison_table, summarize_trace  # noqa: E402
from agent_trace.store import save_trace  # noqa: E402
from case_study.agent import VARIANTS, run_simulated_agent  # noqa: E402
from case_study.workspace import materialize  # noqa: E402


def run_all(out_dir: Path, variants: list) -> list:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for key in variants:
        cfg = VARIANTS[key]
        work = Path(tempfile.mkdtemp(prefix=f"agent-trace-{key}-"))
        try:
            materialize(work, fixed=False)
            tracer = run_simulated_agent(work, cfg)
            trace = tracer.to_trace()
            path = out_dir / f"case_study_{key.replace('+', '_').replace(' ', '_')}.json"
            # Stable names for known variants
            name_map = {
                "baseline": "case_study_baseline.json",
                "prompt_caching": "case_study_caching.json",
                "caching+parallel_tools": "case_study_parallel.json",
                "caching+parallel+prune": "case_study_pruned.json",
            }
            path = out_dir / name_map.get(key, path.name)
            save_trace(trace, path)
            paths.append(path)
            print(f"{key}: {path} success={trace.metadata.get('task_success')}")
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return paths


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "fixtures",
        help="Directory for output traces",
    )
    parser.add_argument(
        "--variants",
        nargs="+",
        default=list(VARIANTS.keys()),
        choices=list(VARIANTS.keys()),
    )
    parser.add_argument(
        "--mode",
        choices=["simulated", "live"],
        default="simulated",
        help="simulated uses local timing model (default). live needs API keys + approval.",
    )
    args = parser.parse_args()
    if args.mode == "live":
        print(
            "Blocked: live mode needs owner approval for API spend. "
            "Use --mode simulated or load fixtures.",
            file=sys.stderr,
        )
        sys.exit(2)
    paths = run_all(args.out, args.variants)
    rows = [summarize_trace(p) for p in paths]
    print()
    print(comparison_table(rows))


if __name__ == "__main__":
    main()
