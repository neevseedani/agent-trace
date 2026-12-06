"""Live Anthropic/OpenAI coding agent (gated).

Do not run until the owner approves API spend under a few dollars.
Keys must come from the environment: ANTHROPIC_API_KEY or OPENAI_API_KEY.
"""

from __future__ import annotations

import os
from pathlib import Path

from case_study.agent import VariantConfig


def assert_spend_approved() -> None:
    if os.environ.get("AGENT_TRACE_ALLOW_SPEND") != "1":
        raise RuntimeError(
            "Refusing live API calls. Set AGENT_TRACE_ALLOW_SPEND=1 only after owner "
            "approval, and keep spend well under a few dollars."
        )


def run_live(workspace: Path, variant: VariantConfig, provider: str = "anthropic"):
    assert_spend_approved()
    if provider == "anthropic" and not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    if provider == "openai" and not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not set")
    raise NotImplementedError(
        "Live agent loop is stubbed until spend is approved. "
        "SDK wrappers in agent_trace.anthropic_wrap / openai_wrap are ready."
    )
