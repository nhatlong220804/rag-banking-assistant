"""Print a summary of a JSONL trace log.

Usage:
    python scripts/summarize_traces.py --path logs/traces.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag.trace import summarize  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", default=str(ROOT / "logs" / "traces.jsonl"))
    args = parser.parse_args()
    path = Path(args.path)
    if not path.exists():
        raise SystemExit(f"trace log not found: {path}")

    records = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    summary = summarize(records)
    print(f"requests: {summary['requests']}")
    print(f"p95 latency (ms): {summary['p95_latency_ms']:.1f}")
    print(f"refusal rate: {summary['refusal_rate']:.3f}")
    cost = summary["mean_cost_usd"]
    print(f"mean cost (usd): {cost:.6f}" if cost is not None else "mean cost (usd): n/a")
    print(f"tools: {summary['tools']}")


if __name__ == "__main__":
    main()
