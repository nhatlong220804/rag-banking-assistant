"""Structured per-request traces, written as JSON lines."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Trace:
    trace_id: str
    question: str
    tool: str = ""
    mode: str = ""
    refused: bool = False
    citations: list[str] = field(default_factory=list)
    scores: list[tuple[str, float]] = field(default_factory=list)
    latency_ms: float = 0.0
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None

    def as_dict(self) -> dict:
        return asdict(self)


class Tracer:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else None

    def write(self, trace: Trace) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(trace.as_dict(), ensure_ascii=False) + "\n")


def summarize(records: list[dict]) -> dict:
    total = len(records)
    latencies = sorted(float(record.get("latency_ms", 0.0)) for record in records)
    p95 = latencies[max(0, math.ceil(0.95 * total) - 1)] if total else 0.0
    costs = [record["cost_usd"] for record in records if record.get("cost_usd") is not None]
    refusals = sum(1 for record in records if record.get("refused"))
    tools: dict[str, int] = {}
    for record in records:
        name = record.get("tool", "")
        tools[name] = tools.get(name, 0) + 1
    return {
        "requests": total,
        "p95_latency_ms": p95,
        "refusal_rate": refusals / total if total else 0.0,
        "mean_cost_usd": sum(costs) / len(costs) if costs else None,
        "tools": tools,
    }
