# ADR 008 — Min-max weighted fusion and product-name metadata filter

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

Two retrieval limits surfaced on golden set v2 (`reports/m1-retrieval.md`):

1. **Fusion**: equal-weight RRF ignores relative score margins. On the 60 unnamed questions
   (no document id), an experiment comparing fusion rules on fixed-600/80 showed:

   | Fusion | Recall@5 unnamed | MRR unnamed |
   |---|---|---|
   | BM25 only | 0.9167 | 0.7511 |
   | RRF k=60, equal | 0.8833 | 0.7553 |
   | RRF k=20, equal | 0.8833 | 0.7567 |
   | Min-max 0.5 / 0.5 | 0.9000 | 0.8228 |
   | **Min-max 0.6 BM25 / 0.4 dense** | **0.9000** | **0.8228** |
   | Min-max 0.7 / 0.3 | 0.9000 | 0.8097 |
   | Min-max 0.8 / 0.2 | 0.9167 | 0.7969 |

2. **Metadata**: the router recognised `POL-xxx` ids but not product names, and chunks only
   carried `doc_id`. Unnamed questions naming a unique product still competed against all
   documents; `routed-no-filter` got 0.600 named / 0.900 unnamed, MRR 0.685.

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| Keep equal RRF | Already implemented | Lower unnamed MRR (0.755 vs 0.823) | Rejected on measurement |
| Min-max weighted fusion | One line, no model, best unnamed MRR | Requires per-query min/max; constant scores become zeros | **Chosen** (0.6 / 0.4) |
| Filter by `doc_id` only (ADR 006) | Small change | Product-named questions still unfiltered | Extended with product matching |
| Free-form semantic product matcher | Handles paraphrases | Needs model/threshold tuning not measured | Deferred; exact product names only |

## Decision

- `HybridIndex` fuses BM25 and dense by per-query min-max normalisation:
  `0.6 * minmax(bm25) + 0.4 * minmax(dense)`. Constant arrays normalise to zeros.
- `read_corpus` attaches the manifest `product` to pages and chunks; `HybridIndex.products`
  maps `doc_id -> product`. `router.product_doc_id(query, products)` matches the longest exact
  product name in the question (case-insensitive). Answerers, rewrite, and eval scripts
  filter to `doc_id(query) or product_doc_id(query, index.products)`.
- The same entity resolution feeds the refusal gate in ADR 004.

## Measured effect (fixed-600/80, golden v2)

| Run | Named recall@5 | Unnamed recall@5 | MRR |
|---|---|---|---|
| `routed-no-filter` | 0.600 | 0.900 | 0.6850 |
| `routed` (doc/product filter) | **1.000** | **1.000** | **0.8196** |
| Hybrid, no filter | 0.500 | 0.900 | 0.6397 |
| BM25, no filter | 0.600 | 0.9167 | 0.6492 |
| Dense, no filter | 0.1167 | 0.6167 | 0.2599 |

Held-out split recall@5 is 1.000 on both sides; MRR is 0.811 dev vs 0.850 held-out. The
embedding benchmark shows all three models tie at 1.000 recall under the filter; MiniLM keeps
the best MRR (0.8196), ahead of potion (0.8036) and mpnet (0.8112).

## Consequences

- Positive: target recall (>= 0.85) and MRR (>= 0.75) are met; unnamed retrieval is now
  deterministic metadata resolution rather than a lucky lexical match.
- Negative (accepted trade-off): exact product names are required; base-product questions
  ("thẻ tín dụng") are ambiguous across 12 variants and are refused. `effective_date` and
  `doc_type` metadata filters remain unimplemented.
- What becomes harder later: real documents need a product/title extractor or catalog to
  build the `doc_id -> product` map; the fusion weights were tuned on 60 unnamed questions.

## Revisit trigger

Reopen when the corpus contains documents sharing a product name, when real user questions
omit the exact product name, or when the unnamed question set is large enough to re-tune
fusion weights out-of-sample.
