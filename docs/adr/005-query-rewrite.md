# ADR 005 — Query rewriting (multi-query and HyDE)

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

M2 asked for multi-query and HyDE with measured delta. Both were implemented in
`src/rag/rewrite.py` and measured on the first 20 answerable questions with
`qwen2.5:7b-instruct` local (`reports/rewrite.md`):

| Method | Recall@5 | MRR | ms/query | LLM calls | Tokens in/out |
|---|---|---|---|---|---|
| baseline (routed) | 0.6500 | 0.2742 | 32.7 | 0 | 0/0 |
| multi-query (3 variants + RRF) | 0.7500 | 0.4425 | 3130.2 | 20 | 1787/1162 |
| HyDE (hypothetical answer + RRF) | 0.6000 | 0.4333 | 3027.7 | 20 | 1527/686 |

Multi-query gains +0.10 recall and +0.17 MRR, but adds about 3.1 seconds per question and one
LLM call. HyDE improves ranking (MRR +0.16) while lowering recall@5 on this small set.

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| No rewriting (default) | 33 ms/query, no extra model call | Recall 0.65 on the 20-question subset | **Chosen default** (latency budget) |
| Multi-query (3 variants) | Best recall 0.75 and MRR 0.44 | ~3.1 s/query breaks the 3 s p95 target; needs an LLM | Implemented, opt-in only |
| HyDE | MRR 0.43 | Recall drops to 0.60; ~3.0 s/query | Implemented, opt-in only |

## Decision

Keep rewriting opt-in (`rewrite_and_search` in `src/rag/rewrite.py`); do not put it on the
default `/chat` path. The default path stays routed retrieval with no extra LLM call. The
original query is always included in the fused lists, so a bad rewrite cannot remove the exact
query's hits.

## Consequences

- Positive: measured delta exists; callers can trade latency for recall explicitly.
- Negative (accepted trade-off): the latency target and the recall lift are in conflict on
  this corpus; multi-query is 120x slower per query.
- What becomes harder later: adding rewrites to `/chat` would require raising the p95 budget
  or running rewriting asynchronously.

## Revisit trigger

Reopen if the p95 latency budget rises above ~4 s, if a faster local model is measured at
under ~500 ms per rewrite, or if held-out recall falls below 0.60 without rewriting.
