# ADR 006 — Filter retrieval by document id when the question names one

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

The plan (M2) asked for metadata filters on `doc_id`, `effective_date`, and `doc_type`.
Only routing was implemented: a question naming `POL-012` went to BM25, but BM25 still ranked
all 302 chunks and could return chunks from other documents that shared the template words.
Measured on the 58 named-document golden questions, that gave recall@5 0.8103 and named MRR
0.687; the supporting chunk was often in the same document but pushed out or buried by chunks
from other documents (see the named-doc misses in `reports/m1-retrieval.md`).

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| No filter (previous default) | Simple, no metadata contract | Named-doc questions compete against every document | Below target on named recall |
| Prompt the model with the id only | No index change | Retrieval still returns wrong documents to the model | Does not fix retrieval |
| Filter candidates by `doc_id` when the question names one | Directly implements the planned metadata filter; small code change | Requires a regex-recognised identifier; no help for prose references ("quy định về thẻ tín dụng") | **Chosen** |

## Decision

`router.doc_id(query)` extracts the first `[A-Z]{2,5}-\d{2,4}` identifier (the same regex
`route` already uses). `HybridIndex.search(..., doc_id=...)` restricts candidates to chunks
whose `doc_id` matches before ranking. `ExtractiveAnswerer`, `GroundedAnswerer`,
`rewrite_and_search`, and every evaluation script pass the filter when the question names a
document. If the named document does not exist in the index, the search returns no hits and
the answer is refused.

## Measured effect

Before/after on the same winning configuration (fixed-600/80, routed, top 5,
`reports/m1-retrieval.md`, `reports/m2-answer.md`, `reports/heldout_split.md`,
`reports/ci_eval.md`):

| Metric | Before | After |
|---|---|---|
| Recall@5 named (n=58) | 0.8103 | **0.9828** |
| Recall@5 unnamed (n=62) | 0.8065 | 0.8065 (unchanged; no id in question) |
| MRR (all 120) | 0.6281 | **0.7013** |
| Extractive citation precision | 0.525 | **0.592** |
| Held-out split recall@5 | 0.8750 (dev 0.792) | **0.9583** (dev 0.8750) |
| CI gate recall@5 (30 q, floor 0.73 → 0.80) | 0.7667 | **0.8333** |

The unnamed half is unchanged by design; it is the next bottleneck.

## Consequences

- Positive: named-document questions now almost always retrieve the supporting chunk, and
  the CI floor was raised from 0.73 to 0.80.
- Negative (accepted trade-off): only id-shaped references get the filter; `effective_date`
  and `doc_type` metadata filters remain unimplemented because the corpus does not vary those
  attributes meaningfully yet.
- What becomes harder later: a question that names a document but asks about a conflicting
  version still trusts the id; no version/date disambiguation exists.

## Update — superseded measurements (golden v2, corpus v2)

The numbers above were measured on golden v1 (130 questions) and are kept as history. Golden
v2 (ADR 007) gives every document a unique product name and one value per fact family;
ADR 008 extends this filter to exact product names and replaces equal-weight RRF with
min-max weighted fusion. On golden v2, `routed` with the document/product filter reaches
recall@5 1.000 named / 1.000 unnamed and MRR 0.8196, versus 0.600 / 0.900 and MRR 0.685 for
`routed-no-filter` (`reports/m1-retrieval.md`). Citation precision is 0.975 and refusal
accuracy 1.000 (`reports/m2-answer.md`). See ADR 007 and ADR 008 for the current numbers and
caveats.

## Revisit trigger

Reopen when questions are generated from real multi-version policies, or when unnamed
recall becomes the blocker and a metadata-aware reranker is measured.
