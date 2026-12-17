# ADR 003 — Hybrid retrieval, routing, and reranking

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

Neither BM25 nor dense wins on both halves of the golden set (`reports/m1-retrieval.md`,
fixed-600/80, clean Unicode corpus):

| Method | Recall@5 named (n=58) | Recall@5 unnamed (n=62) | MRR (all) |
|---|---|---|---|
| bm25 | 0.8103 | 0.7097 | 0.5999 |
| dense | 0.1207 | 0.7903 | 0.3026 |
| hybrid (RRF k=60) | 0.4483 | 0.8065 | 0.4271 |
| routed (BM25 for ids, hybrid otherwise) | 0.9828 | 0.8065 | 0.7013 |
| reranked (heading config, 30-question subset, pool 10) | 1.0000 (n=10) | 0.8500 (n=20) | 0.6939 |

The fused index is what makes paraphrase questions work, but an identifier question
("Theo POL-012 ...") still needs BM25 and a metadata filter to the named document (ADR 006);
routing keeps the best of both (0.983 named / 0.807 unnamed, MRR 0.701). The cross-encoder was measured on a 30-question subset because it costs
~0.4 s per pair on CPU (~4 s for a pool of 10), and it was not adopted for the default path
because of that latency.

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| BM25 only | Named recall 0.810 (without metadata filter) | Unnamed 0.710 | Fails paraphrase questions |
| Dense only | Best single unnamed signal 0.790 | Named 0.121 | Fails exact identifiers |
| Hybrid RRF | Best unnamed recall 0.806 | Named 0.448 | Identifiers diluted by dense |
| Routed + doc-id filter | 0.983 named / 0.806 unnamed, MRR 0.701 | Depends on the identifier regex | **Chosen default** (ADR 006) |
| Routed + cross-encoder rerank | Subset named 1.000 / unnamed 0.850, MRR 0.694 | ~4 s/query on CPU; measured on only 30 questions | Implemented, measured, not adopted by default |

## Decision

Default to routed retrieval: `route(query)` sends document-id (`[A-Z]{2,5}-\d{2,4}`) and
quoted-phrase queries to BM25, everything else to hybrid RRF (equal weights, k=60). The
cross-encoder reranker stays in `src/rag/rerank.py` behind an explicit call: on CPU it costs
~0.4 s per candidate pair, which breaks the 3 s p95 target for a pool of even 10.

## Consequences

- Positive: no reranker model on the hot path; one routing rule captures the measured
  complementarity; URL/answer code stays small.
- Negative (accepted trade-off): document-id regex only recognises id-shaped strings; a
  question that names a document in prose ("quy định về thẻ tín dụng") goes to hybrid.
- What becomes harder later: introducing a reranker changes both latency and unnamed recall;
  it needs its own measured delta before adoption.

## Revisit trigger

Reopen if a GPU or faster cross-encoder brings rerank under ~500 ms per query, or if the
reranker is measured on the full 120 questions and improves both halves.
