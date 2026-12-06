"""Span and trace data model for agent profiling."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class SpanKind(str, Enum):
    LLM = "llm"
    TOOL = "tool"
    AGENT = "agent"
    OTHER = "other"


@dataclass
class Span:
    name: str
    kind: SpanKind
    start_ms: float
    end_ms: float
    span_id: str = field(default_factory=lambda: uuid.uuid4().hex[:16])
    parent_id: Optional[str] = None
    attributes: Dict[str, Any] = field(default_factory=dict)
    # LLM fields
    model: Optional[str] = None
    tokens_in: int = 0
    tokens_out: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float = 0.0
    # Tool fields
    tool_name: Optional[str] = None
    success: Optional[bool] = None
    error: Optional[str] = None

    @property
    def duration_ms(self) -> float:
        return max(0.0, self.end_ms - self.start_ms)

    @property
    def cache_hit(self) -> bool:
        return self.cache_read_tokens > 0

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["kind"] = self.kind.value
        data["duration_ms"] = self.duration_ms
        data["cache_hit"] = self.cache_hit
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Span":
        known = {
            "name",
            "kind",
            "start_ms",
            "end_ms",
            "span_id",
            "parent_id",
            "attributes",
            "model",
            "tokens_in",
            "tokens_out",
            "cache_read_tokens",
            "cache_write_tokens",
            "cost_usd",
            "tool_name",
            "success",
            "error",
        }
        kwargs = {k: v for k, v in data.items() if k in known}
        kwargs["kind"] = SpanKind(kwargs.get("kind", "other"))
        kwargs.setdefault("attributes", {})
        return cls(**kwargs)


@dataclass
class Trace:
    name: str
    spans: List[Span] = field(default_factory=list)
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def start_ms(self) -> float:
        if not self.spans:
            return 0.0
        return min(s.start_ms for s in self.spans)

    @property
    def end_ms(self) -> float:
        if not self.spans:
            return 0.0
        return max(s.end_ms for s in self.spans)

    @property
    def duration_ms(self) -> float:
        return max(0.0, self.end_ms - self.start_ms)

    def total_tokens_in(self) -> int:
        return sum(s.tokens_in for s in self.spans)

    def total_tokens_out(self) -> int:
        return sum(s.tokens_out for s in self.spans)

    def total_cost_usd(self) -> float:
        return sum(s.cost_usd for s in self.spans)

    def llm_spans(self) -> List[Span]:
        return [s for s in self.spans if s.kind == SpanKind.LLM]

    def tool_spans(self) -> List[Span]:
        return [s for s in self.spans if s.kind == SpanKind.TOOL]

    def children_of(self, span_id: str) -> List[Span]:
        return [s for s in self.spans if s.parent_id == span_id]

    def critical_path(self) -> List[str]:
        """Longest root-to-leaf path by duration (critical path for wall time)."""
        by_id = {s.span_id: s for s in self.spans}
        children: Dict[Optional[str], List[Span]] = {}
        for s in self.spans:
            children.setdefault(s.parent_id, []).append(s)

        best_path: List[str] = []
        best_cost = -1.0

        def dfs(span: Span, path: List[str], cost: float) -> None:
            nonlocal best_path, best_cost
            path = path + [span.span_id]
            cost = cost + span.duration_ms
            kids = children.get(span.span_id, [])
            if not kids:
                if cost > best_cost:
                    best_cost = cost
                    best_path = path
                return
            for kid in kids:
                dfs(kid, path, cost)

        roots = children.get(None, [])
        # Also treat spans whose parent is missing as roots
        for s in self.spans:
            if s.parent_id is not None and s.parent_id not in by_id:
                roots.append(s)
        if not roots and self.spans:
            roots = list(self.spans)

        for root in roots:
            dfs(root, [], 0.0)
        return best_path

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "trace_id": self.trace_id,
            "metadata": self.metadata,
            "start_ms": self.start_ms,
            "end_ms": self.end_ms,
            "duration_ms": self.duration_ms,
            "total_tokens_in": self.total_tokens_in(),
            "total_tokens_out": self.total_tokens_out(),
            "total_cost_usd": self.total_cost_usd(),
            "critical_path": self.critical_path(),
            "spans": [s.to_dict() for s in self.spans],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Trace":
        spans = [Span.from_dict(s) for s in data.get("spans", [])]
        return cls(
            name=data.get("name", "trace"),
            spans=spans,
            trace_id=data.get("trace_id", uuid.uuid4().hex),
            metadata=data.get("metadata", {}),
        )
