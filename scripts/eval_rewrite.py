"""Measure multi-query and HyDE deltas on a golden subset.

Usage (local Ollama example):
    $env:LLM_BASE_URL="http://localhost:11434/v1"
    $env:LLM_API_KEY="ollama"
    $env:LLM_MODEL="qwen2.5:7b-instruct"
    python scripts/eval_rewrite.py --limit 20 --mode both

Writes reports/rewrite.md. Measures retrieval only; generation is not scored here.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag.chunk import chunk_pages  # noqa: E402
from src.rag.golden import support_ids  # noqa: E402
from src.rag.ingest import read_corpus  # noqa: E402
from src.rag.llm import estimate_cost, from_env  # noqa: E402
from src.rag.metrics import mrr, recall_at_k  # noqa: E402
from src.rag.retrieve import HybridIndex  # noqa: E402
from src.rag.rewrite import rewrite_and_search  # noqa: E402
from src.rag.router import doc_id, product_doc_id, route  # noqa: E402

CORPUS = ROOT / "data" / "corpus"
GOLDEN = ROOT / "eval" / "golden.jsonl"
REPORT = ROOT / "reports" / "rewrite.md"
MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class FastEmbedder:
    def __init__(self, model_name: str = MODEL) -> None:
        from fastembed import TextEmbedding

        self.model = TextEmbedding(model_name=model_name)

    def embed(self, texts: list[str]):
        return list(self.model.embed(texts))


class CountingLLM:
    """Wrap the client so token usage is summed across calls, not just the last one."""

    def __init__(self, inner) -> None:
        self.inner = inner
        self.calls = 0
        self.tokens_in = 0
        self.tokens_out = 0

    def complete(self, system: str, user: str) -> str:
        reply = self.inner.complete(system, user)
        self.calls += 1
        self.tokens_in += getattr(self.inner, "last_tokens_in", None) or 0
        self.tokens_out += getattr(self.inner, "last_tokens_out", None) or 0
        return reply

    def __getattr__(self, name):
        return getattr(self.inner, name)


def score_run(index, rows, chunks, llm=None, mode=None) -> dict:
    recalls, reciprocal_ranks, latencies = [], [], []
    tokens_in = tokens_out = 0
    started = time.perf_counter()
    for row in rows:
        gold = support_ids(row, chunks)
        begin = time.perf_counter()
        if mode is None:
            hits = index.search(
                row["question"],
                k=5,
                mode=route(row["question"]),
                doc_id=doc_id(row["question"])
                or product_doc_id(row["question"], index.products),
            )
        else:
            before_in = getattr(llm, "tokens_in", 0)
            before_out = getattr(llm, "tokens_out", 0)
            hits = rewrite_and_search(index, row["question"], llm, mode)
            tokens_in += getattr(llm, "tokens_in", 0) - before_in
            tokens_out += getattr(llm, "tokens_out", 0) - before_out
        latencies.append(time.perf_counter() - begin)
        ids = [hit.chunk.chunk_id for hit in hits]
        recalls.append(recall_at_k(ids, gold, k=5))
        reciprocal_ranks.append(mrr(ids, gold))
    elapsed = time.perf_counter() - started
    return {
        "recall": sum(recalls) / max(len(recalls), 1),
        "mrr": sum(reciprocal_ranks) / max(len(reciprocal_ranks), 1),
        "ms_per_query": elapsed * 1000 / max(len(rows), 1),
        "p95_ms": sorted(latency * 1000 for latency in latencies)[
            max(0, int(round(0.95 * (len(latencies) - 1))))
        ],
        "llm_calls": 0 if mode is None else len(rows),
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--mode", choices=["multi-query", "hyde", "both"], default="both")
    args = parser.parse_args()

    llm = from_env()
    if llm is None:
        raise SystemExit(
            "No LLM configured; set LLM_BASE_URL, LLM_API_KEY, LLM_MODEL (local Ollama works)"
        )

    rows = [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line]
    rows = [row for row in rows if row["gold"]][: args.limit]
    llm = CountingLLM(llm)
    pages = read_corpus(CORPUS)
    chunks = chunk_pages(pages, strategy="fixed", size=600, overlap=80)
    index = HybridIndex(chunks, embedder=FastEmbedder())

    modes = ["multi-query", "hyde"] if args.mode == "both" else [args.mode]
    results = {"baseline": score_run(index, rows, chunks)}
    for mode in modes:
        results[mode] = score_run(index, rows, chunks, llm=llm, mode=mode)

    total_in = sum(result["tokens_in"] for result in results.values())
    total_out = sum(result["tokens_out"] for result in results.values())
    cost = estimate_cost(total_in, total_out)
    lines = [
        "# Query rewriting — multi-query and HyDE (measured)",
        "",
        "Generated by `python scripts/eval_rewrite.py`.",
        "",
        f"- Model: `{llm.model}` at `{llm.base_url}`",
        f"- Questions: {len(rows)} answerable from the golden set",
        "- Retrieval: routed (BM25 for ids/quoted phrases, hybrid otherwise), top 5",
        f"- Rewrite tokens: in={total_in}, out={total_out}, "
        f"cost={'n/a' if cost is None else f'${cost:.6f}'}",
        "",
        "| Method | Recall@5 | MRR | ms/query | p95 ms | LLM calls | Tokens in/out |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, result in results.items():
        lines.append(
            f"| {name} | {result['recall']:.4f} | {result['mrr']:.4f} | "
            f"{result['ms_per_query']:.1f} | {result['p95_ms']:.1f} | "
            f"{result['llm_calls']} | {result['tokens_in']}/{result['tokens_out']} |"
        )

    lines += [
        "",
        "## Reading",
        "",
        "- Each rewrite mode costs one extra LLM call per question; the original query is "
        "always included in the fused lists, so an unhelpful rewrite cannot erase the "
        "exact-match path.",
        "- The local 7B model runs at $0 API cost; on a hosted model the extra call is the cost, "
        "read from `LLM_PRICE_IN_PER_1M` / `LLM_PRICE_OUT_PER_1M` when set.",
        "- This measures retrieval only. Rewriting was not adopted in the default path unless "
        "it improves recall enough to justify the extra model call.",
    ]

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {REPORT}")
    for name, result in results.items():
        print(
            f"{name}: recall={result['recall']:.4f} mrr={result['mrr']:.4f} "
            f"{result['ms_per_query']:.1f}ms/query"
        )


if __name__ == "__main__":
    main()
