
"""Tracing: JSON lines, summary statistics, and token cost estimation."""

import json

from src.rag.llm import estimate_cost
from src.rag.trace import Trace, Tracer, summarize


def test_a_trace_is_written_as_one_json_line(tmp_path):
    path = tmp_path / "traces.jsonl"
    tracer = Tracer(path)

    tracer.write(Trace(trace_id="t1", question="phí là gì", tool="search_policy", latency_ms=12.5))

    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1
    assert rows[0]["trace_id"] == "t1"
    assert rows[0]["latency_ms"] == 12.5


def test_no_path_means_tracing_is_a_noop():
    tracer = Tracer(None)

    tracer.write(Trace(trace_id="t1", question="q"))


def test_summarize_reports_p95_refusal_rate_and_cost():
    rows = [
        {"tool": "search_policy", "refused": False, "latency_ms": 10.0, "cost_usd": 0.002},
        {"tool": "search_policy", "refused": True, "latency_ms": 20.0, "cost_usd": None},
        {"tool": "count_facts", "refused": False, "latency_ms": 30.0, "cost_usd": None},
        {"tool": "search_policy", "refused": False, "latency_ms": 40.0, "cost_usd": 0.004},
    ]

    summary = summarize(rows)

    assert summary["requests"] == 4
    assert summary["p95_latency_ms"] == 40.0
    assert summary["refusal_rate"] == 0.25
    assert summary["mean_cost_usd"] == 0.003
    assert summary["tools"] == {"search_policy": 3, "count_facts": 1}


def test_empty_summary_is_safe():
    assert summarize([])["requests"] == 0


def test_cost_is_unknown_without_prices(monkeypatch):
    monkeypatch.delenv("LLM_PRICE_IN_PER_1M", raising=False)
    monkeypatch.delenv("LLM_PRICE_OUT_PER_1M", raising=False)

    assert estimate_cost(1000, 100) is None


def test_cost_uses_configured_prices(monkeypatch):
    monkeypatch.setenv("LLM_PRICE_IN_PER_1M", "1.0")
    monkeypatch.setenv("LLM_PRICE_OUT_PER_1M", "2.0")

    assert estimate_cost(1_000_000, 500_000) == 2.0
