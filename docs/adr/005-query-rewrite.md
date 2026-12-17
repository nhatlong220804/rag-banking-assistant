# ADR 005 — Query rewriting (multi-query and HyDE)

| Field | Value |
|---|---|
| Status | accepted (legacy corpus v1 measurement; needs an LLM re-run on v2) |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

M2 asked for multi-query and HyDE with measured delta. Both were implemented in
`src/rag/rewrite.py` and measured on the first 20 answerable questions with
`qwen2.5:7b-instruct` local (`reports/rewrite.md`):

| Method | Recall@5 | MRR | ms/query | LLM calls | Tokens in/out |
|---|---|---|---|---|---|
| baseline (routed) | 0.9500 | 0.7558 | 3.6 | 0 | 0/0 |
| multi-query (3 variants + RRF) | 0.9500 | 0.7517 | 2819.9 | 20 | 1712/1119 |
| HyDE (hypothetical answer + RRF) | 0.9500 | 0.6808 | 2693.9 | 20 | 1452/929 |

On the 20-question subset baseline recall is already 0.95, so neither rewriter gains recall;
multi-query leaves MRR flat (0.756 -> 0.752) and HyDE drops it (0.681), at ~2.8 seconds and
one LLM call per question.

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| No rewriting (default) | 3.6 ms/query, no extra model call | Recall 0.95 on the 20-question subset | **Chosen default** (latency budget) |
| Multi-query (3 variants) | Recall unchanged at 0.95, MRR flat 0.752 | ~2.8 s/query breaks the 3 s p95 target; needs an LLM | Implemented, opt-in only |
| HyDE | Recall unchanged at 0.95 | MRR drops to 0.681; ~2.7 s/query | Implemented, opt-in only |

## Decision

Keep rewriting opt-in (`rewrite_and_search` in `src/rag/rewrite.py`); do not put it on the
default `/chat` path. The default path stays routed retrieval with no extra LLM call. The
original query is always included in the fused lists, so a bad rewrite cannot remove the exact
query's hits.

## Consequences

- Positive: measured delta exists; callers can trade latency for recall explicitly.
- Negative (accepted trade-off): ~2.8 s/query is ~780x slower than baseline and buys no
  recall on this set.
- What becomes harder later: adding rewrites to `/chat` would require raising the p95 budget
  or running rewriting asynchronously.

## Revisit trigger

Reopen if the p95 latency budget rises above ~4 s, if a faster local model is measured at
under ~500 ms per rewrite, or if held-out recall falls below 0.60 without rewriting.
