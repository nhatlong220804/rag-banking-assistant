# ADR 003 — Hybrid retrieval, routing, and reranking

| Field | Value |
|---|---|
| Status | accepted (fusion updated by ADR 008; re-measured on golden v2) |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

Neither BM25 nor dense wins on both halves of golden v2 (`reports/m1-retrieval.md`,
fixed-600/80, clean Unicode corpus, 60 named + 60 unnamed answerable):

| Method | Recall@5 named (n=60) | Recall@5 unnamed (n=60) | MRR (all) |
|---|---|---|---|
| bm25 | 0.6000 | 0.9167 | 0.6492 |
| dense | 0.1167 | 0.6167 | 0.2599 |
| hybrid (min-max 0.6 BM25 / 0.4 dense, ADR 008) | 0.5000 | 0.9000 | 0.6397 |
| routed-no-filter (BM25 for ids, hybrid otherwise) | 0.6000 | 0.9000 | 0.6850 |
| routed + doc/product metadata filter | 1.0000 | 1.0000 | 0.8196 |
| reranked (heading config, 30-question subset, pool 10) | 1.0000 (n=9) | 1.0000 (n=21) | 0.8883 |

The dense model is weak on document identifiers (0.117 named), which only a lexical index or
metadata filter can exploit. Routing sends identifiers to BM25 and paraphrases to hybrid;
the document/product filter resolves the identified document before ranking (ADR 006, ADR
008). The cross-encoder was measured on a 30-question subset because it costs ~0.4 s per pair
on CPU (~4 s for a pool of 10), and it remains off the default path because of that latency
(and because it improves only a small subset).

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| BM25 only | Best unnamed recall without filter (0.917) | Named 0.600; no dense paraphrase signal | Fails identifier lookup without filter |
| Dense only | Semantic paraphrase signal | Named 0.117 | Fails exact identifiers |
| Hybrid only | Combines both signals | Named 0.500 without filter | Weaker than routing + filter |
| Routed + doc/product filter | 1.000 named / 1.000 unnamed, MRR 0.820 | Depends on id regex or exact product name | **Chosen default** |
| Routed + cross-encoder rerank | Subset MRR 0.888 | ~4 s/query on CPU; measured on only 30 questions | Implemented, measured, not adopted by default |

## Decision

Default to routed retrieval: `route(query)` sends document-id (`[A-Z]{2,5}-\d{2,4}`) and
quoted-phrase queries to BM25, everything else to hybrid weighted min-max fusion (BM25 0.6 /
dense 0.4; ADR 008). Resolve `doc_id(query) or product_doc_id(query, index.products)` and
filter candidates to that document. The cross-encoder reranker stays in `src/rag/rerank.py`
behind an explicit call: on CPU it costs ~0.4 s per candidate pair, which breaks the 3 s p95
target for a pool of even 10.

## Consequences

- Positive: no reranker model on the hot path; one routing rule plus metadata filter captures
  the measured complementarity; answer code stays small.
- Negative (accepted trade-off): only id-shaped strings or exact product names trigger the
  filter; a question that names a document in prose ("quy định về thẻ tín dụng") goes to
  hybrid/entity gate.
- What becomes harder later: introducing a reranker changes both latency and unnamed recall;
  it needs its own measured delta before adoption.

## Revisit trigger

Reopen if a GPU or faster cross-encoder brings rerank under ~500 ms per query, or if the
reranker is measured on the full 120 questions and improves both halves.
