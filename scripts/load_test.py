"""Load test /chat against a running server and write reports/load_test.md.

Usage:
    python scripts/load_test.py --url http://127.0.0.1:8000 --concurrency 20,50 --requests 60

Questions come from the golden set, sliced into disjoint batches per concurrency round,
so each round is a cold-cache retrieval workload. 429 responses from the rate limiter are
counted separately from server errors (5xx/connection failures).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "eval" / "golden.jsonl"
REPORT = ROOT / "reports" / "load_test.md"


def load_questions() -> list[str]:
    rows = [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line]
    return [row["question"] for row in rows if row["gold"]]


def wait_for_health(base_url: str, timeout: float = 180.0) -> dict:
    deadline = time.monotonic() + timeout
    last_error = ""
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=5) as response:
                body = json.loads(response.read().decode("utf-8"))
            if body.get("status") == "ok":
                return body
            last_error = str(body.get("error") or body.get("status"))
        except OSError as error:
            last_error = str(error)
        time.sleep(1.0)
    raise SystemExit(f"server at {base_url} never became healthy: {last_error}")


def one_request(base_url: str, question: str) -> tuple[float, int, str]:
    payload = json.dumps({"question": question}).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/chat",
        data=payload,
        headers={"content-type": "application/json"},
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            response.read()
            status = response.status
            error = "" if status < 400 else response.reason
    except urllib.error.HTTPError as exc:
        status = exc.code
        error = exc.read().decode("utf-8", errors="replace")
    except OSError as exc:
        status = 0
        error = str(exc)
    return time.perf_counter() - started, status, error


def percentile(values: list[float], share: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round(share * (len(ordered) - 1))))
    return ordered[index]


def run_round(base_url: str, questions: list[str], concurrency: int) -> dict:
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(
            pool.map(
                lambda item: one_request(base_url, item[1]),
                list(enumerate(questions)),
            )
        )
    wall = time.perf_counter() - started
    latencies = [result[0] * 1000 for result in results if result[1] == 200]
    limited = sum(1 for result in results if result[1] == 429)
    errors = [result for result in results if result[1] not in (200, 429)]
    return {
        "concurrency": concurrency,
        "requests": len(questions),
        "ok": len(latencies),
        "rate_limited": limited,
        "errors": len(errors),
        "error_rate": len(errors) / max(len(questions), 1),
        "wall_s": wall,
        "throughput": len(questions) / max(wall, 1e-9),
        "mean_ms": statistics.mean(latencies) if latencies else 0.0,
        "p50_ms": percentile(latencies, 0.50),
        "p95_ms": percentile(latencies, 0.95),
        "p99_ms": percentile(latencies, 0.99),
        "first_errors": [result[2][:160] for result in errors[:3]],
    }


def slices(pool: list[str], rounds: int, size: int) -> list[list[str]]:
    if len(pool) >= rounds * size:
        return [pool[index * size : (index + 1) * size] for index in range(rounds)]
    repeated = (pool * (rounds * size // max(len(pool), 1) + 1))[: rounds * size]
    return [repeated[index * size : (index + 1) * size] for index in range(rounds)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--concurrency", default="20,50")
    parser.add_argument("--requests", type=int, default=60)
    parser.add_argument("--report", default=str(REPORT))
    args = parser.parse_args()

    base_url = args.url.rstrip("/")
    health = wait_for_health(base_url)
    concurrency_levels = [int(part) for part in args.concurrency.split(",") if part.strip()]
    batches = slices(load_questions(), len(concurrency_levels), args.requests)

    rounds = [
        run_round(base_url, batch, level)
        for level, batch in zip(concurrency_levels, batches, strict=True)
    ]
    after = wait_for_health(base_url, timeout=10.0)

    lines = [
        "# Load test — /chat",
        "",
        "Generated by `python scripts/load_test.py`.",
        "",
        f"- Target: `{base_url}`",
        f"- Health before: chunks={health.get('chunks')}, documents={health.get('documents')}, "
        f"llm_configured={health.get('llm_configured')}, rate_limit={health.get('rate_limit')}",
        f"- Health after: cache={after.get('cache')}",
        f"- Requests per round: {args.requests} (disjoint golden-set batches, cold cache)",
        "",
        "| Concurrency | Requests | OK | Rate-limited | Errors | p50 ms | p95 ms | p99 ms | "
        "Throughput req/s |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rounds:
        lines.append(
            f"| {row['concurrency']} | {row['requests']} | {row['ok']} | "
            f"{row['rate_limited']} | {row['errors']} | {row['p50_ms']:.1f} | "
            f"{row['p95_ms']:.1f} | {row['p99_ms']:.1f} | {row['throughput']:.1f} |"
        )

    lines += [
        "",
        "## Reading",
        "",
        "- The default answerer is extractive, so this measures retrieval + FastAPI overhead, "
        "not LLM latency.",
        "- Batches are disjoint slices of the golden set, so both rounds are cold-cache "
        "retrieval workloads (at most the golden set's own duplicate questions hit the cache).",
        "- `Rate-limited` counts 429 responses from the in-memory guardrail. The default is "
        "30 requests / 60 seconds per client host; raise `RATE_LIMIT` to measure raw capacity.",
        "- The p95 target in PLAN.md is <= 3000 ms for a non-streaming request.",
    ]
    if any(row["errors"] for row in rounds):
        lines += ["", "## Errors", ""]
        for row in rounds:
            for error in row["first_errors"]:
                lines.append(f"- concurrency {row['concurrency']}: `{error}`")

    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {report_path}")
    for row in rounds:
        print(
            f"c={row['concurrency']} ok={row['ok']}/{row['requests']} "
            f"limited={row['rate_limited']} err={row['error_rate']:.3f} "
            f"p95={row['p95_ms']:.1f}ms throughput={row['throughput']:.1f}/s"
        )


if __name__ == "__main__":
    sys.exit(main())
