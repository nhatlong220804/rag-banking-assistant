# ADR 004 — Refusal policy

| Field | Value |
|---|---|
| Status | accepted (updated for golden v2) |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

The system must refuse out-of-scope questions instead of inventing an answer. RRF/weighted
scores are not comparable across retrieval modes (BM25 returns 0 when a term appears in every
chunk), so a single score threshold does not work. On golden v2 there are 30 out-of-scope
questions; an overlap-only threshold of 0.3 refused only 8/30 because out-of-scope questions
share policy boilerplate ("phí", "hạn mức", "ngày", "ngân hàng") with the corpus. Golden v2
also makes every document's product name unique and every answerable question names either a
`POL-xxx` id or an exact product name.

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| Retrieval score threshold | Simple | Scores not comparable across modes | Rejected on measurement |
| Lexical overlap 0.3 only | No metadata requirement | Refuses 8/30 out-of-scope questions on v2 | Too weak with boilerplate |
| Entity gate + lexical overlap 0.3 | Refuses questions that identify no indexed document/product; keeps a second guard when an entity is named | Base-product-only questions ("thẻ tín dụng") are refused as ambiguous across 12 variants; tuned on the same 30 questions | **Chosen for extractive** |
| Model self-refusal (grounded) | Refused 10/10 on legacy v1 | Depends on the model; legacy measurement predates v2 | Used together with code checks, not instead of |

## Decision

- **Entity gate** (extractive and grounded): when the index has product metadata and the
  question names neither a known `POL-xxx` document id nor an exact product name from the
  manifest, refuse immediately with `"Không đủ thông tin trong tài liệu."` without calling
  the LLM. A named id/product that has no hits is refused too.
- **Extractive overlap guard**: after entity resolution, refuse when the share of non-stopword
  question tokens present in the selected chunk is below 0.3.
- **Grounded guard**: accept an answer only if it cites at least one chunk id that was in the
  retrieved context; otherwise refuse (`answer had no valid citation`). A model refusal is
  passed through.

## Measured (golden v2, corpus v2)

Sweep (`reports/m2-answer.md`; all three overlap values behave the same because the entity
gate rejects the 30 out-of-scope questions first):

| Setting | Share answered (120) | Citation precision | Refusal accuracy (30 unanswerable) |
|---|---|---|---|
| extractive, overlap 0.1 + entity gate | 1.000 | 0.975 | 1.000 |
| extractive, overlap 0.2 + entity gate | 1.000 | 0.975 | 1.000 |
| extractive, overlap 0.3 + entity gate | 1.000 | 0.975 | 1.000 |
| grounded, local 7B model | 81/120 answered | 0.599 | 1.000 (10/10) — **legacy corpus v1** |

Dev vs held-out (post-hoc): citation precision 0.978 vs 0.963, refusal 1.000 vs 1.000
(n=27 vs 3 unanswerable).

## Consequences

- Positive: no hallucination is possible on the extractive path; out-of-scope questions
  outside the corpus are refused 30/30; all answerable questions are answered.
- Negative (accepted trade-off): the entity gate refuses a generic base-product question
  instead of asking which of the 12 variants the user means; the 30 unanswerable questions
  are also the tuning set, and a second unanswerable set is still needed.
- What becomes harder later: a conversational follow-up without a product name will be
  refused unless the UI carries the selected product/document into the request.

## Revisit trigger

Reopen if refusal accuracy on fresh out-of-scope questions falls below 0.80, if false
refusals on real base-product questions are unacceptable, or if an entity-echo heuristic is
measured for ambiguous product mentions.
