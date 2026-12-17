# ADR 003 — Hybrid retrieval, routing, and reranking

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

Neither BM25 nor dense wins on both halves of the golden set (`reports/m1-retrieval.md`,
heading-600/80):

| Method | Recall@5 named (n=53) | Recall@5 unnamed (n=67) | MRR (all) |
|---|---|---|---|
| bm25 | 0.5660 | 0.7313 | 0.3082 |
| dense | 0.0000 | 0.8955 | 0.3558 |
| hybrid (RRF k=60) | 0.2075 | 0.9104 | 0.3761 |
| routed (BM25 for ids, hybrid otherwise) | 0.5660 | 0.9104 | 0.4261 |
| reranked (routed + cross-encoder on top 20) | 0.6038 | 0.8209 | 0.4381 |

The fused index is the only configuration that answers both paraphrase and exact-term
questions well, but an identifier question ("Theo POL-012 ...") still needs BM25. A
cross-encoder improves the named half and overall MRR, but it drops the unnamed half.

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| BM25 only | Best named recall | Unnamed 0.731 | Fails paraphrase questions |
| Dense only | Best single unnamed signal 0.896 | Named 0.000 | Fails exact identifiers |
| Hybrid RRF | Best unnamed recall 0.910 | Named 0.208 | Identifiers diluted by dense |
| Routed (identifier regex -> BM25, else hybrid) | 0.566 named / 0.910 unnamed, MRR 0.426 | Depends on the identifier regex | **Chosen default** |
| Routed + cross-encoder rerank | Highest MRR 0.438, named 0.604 | Unnamed falls to 0.821; extra model cost and latency | Implemented, measured, not adopted |

## Decision

Default to routed retrieval: `route(query)` sends document-id (`[A-Z]{2,5}-\d{2,4}`) and
quoted-phrase queries to BM25, everything else to hybrid RRF (equal weights, k=60). The
cross-encoder reranker stays in `src/rag/rerank.py` behind an explicit call because its gain
on named queries costs more on paraphrase queries than it is worth for this corpus.

## Consequences

- Positive: no reranker model on the hot path; one routing rule captures the measured
  complementarity; URL/answer code stays small.
- Negative (accepted trade-off): document-id regex only recognises id-shaped strings; a
  question that names a document in prose ("quy định về thẻ tín dụng") goes to hybrid.
- What becomes harder later: introducing a reranker changes both latency and unnamed recall;
  it needs its own measured delta before adoption.

## Revisit trigger

Reopen if a held-out set shows named-doc queries are important enough to accept the rerank
drop on unnamed queries, or if a reranker is measured to improve both halves.
