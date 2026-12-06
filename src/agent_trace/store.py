"""Load and save traces as JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Union

from agent_trace.spans import Trace

PathLike = Union[str, Path]


def save_trace(trace: Trace, path: PathLike) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(trace.to_dict(), indent=2) + "\n", encoding="utf-8")
    return out


def load_trace(path: PathLike) -> Trace:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return Trace.from_dict(data)
