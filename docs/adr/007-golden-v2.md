# ADR 007 — Golden set v2: unambiguous corpus, questions, and grading

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

Golden v1 (130 questions) was templated from random paragraphs: a page could hold several
fee/limit/day sentences with different random values, parameters changed paragraph by
paragraph, and unnamed questions did not identify a document. Consequences measured on v1:

- citation precision capped at 0.592 (0.525 before the doc-id filter): a cited chunk could be
  valid yet not match the randomly sampled `answer_hint`;
- unnamed recall/MRR was measuring an arbitrary sampled value, not whether retrieval found a
  valid answer (0.806 recall / 0.701 MRR);
- support matching used substring checks, so hint `1` matched `10 ngày`.

A lenient alternative ("accept any chunk in the question's section with the right kind") gave
trivially 1.000 recall/MRR on v1 and would not test ranking.

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| Keep v1 and grade leniently | No corpus rebuild | Metric becomes trivially 1.0; ranking untested | Not informative |
| Keep v1 and keep strict grading | Historical continuity | Questions remain ambiguous; targets unreachable honestly | Misleading |
| Rebuild a v2 corpus + golden set | One answer per question; token-aware grading; 6 families; 30 unanswerable | Invalidates v1 numbers; grounded/rewrite reports need LLM rerun to refresh | **Chosen** |

## Decision

- **Corpus v2** (`scripts/build_corpus.py`): 60 documents = 5 product bases x 12 tiers, so
  every document has a unique product name; one fee, limit, income and duration value per
  document; training-free cleaning only treats the first 2 and last 1 non-empty lines as
  furniture so repeated body paragraphs are not dropped.
- **Golden v2** (`scripts/build_eval.py`): 150 questions = 6 fact families (fee, limit,
  income, process, return, dispute) x 20 (10 named-doc, 10 unnamed product-named, 120
  answerable) + 30 out-of-scope questions; post-hoc 80/20 split.
- **Grading** (`src/rag/golden.py`): a chunk supports a row iff it is in the row's document,
  contains the family cue phrase, and contains the exact whole fact (days token boundary,
  amount with `đồng`). `tests/test_golden_data.py` locks the stratification.
- **Answer selection** (`src/rag/answer.py`): quotes the best-matching sentence with the
  requested unit (days vs amount) instead of any sentence with a digit.

## Measured effect (v1 strict -> v2)

| Metric | v1 (after doc filter) | v2 (with doc/product filter) |
|---|---|---|
| Named recall@5 | 0.983 | **1.000** |
| Unnamed recall@5 | 0.806 | **1.000** |
| MRR | 0.701 | **0.820** |
| Extractive citation precision | 0.592 | **0.975** |
| Refusal accuracy | 0.600 (n=10) | **1.000** (n=30) |
| Share answered | 1.000 | 1.000 |

These are not apples-to-apples: v2 questions are unambiguous, so the strict check can now
expect a single fact, and every answerable question names an entity the metadata filter can
use. The `routed-no-filter` ablation (0.600 named / 0.900 unnamed, MRR 0.685) and the
template caveat are reported next to the headline numbers.

## Consequences

- Positive: every metric has a precise definition; 30 unanswerable questions instead of 10;
  data and grading tests catch balance, duplicate-question, and substring bugs.
- Negative (accepted trade-off): corpus/topic is still synthetic and templated; grounded and
  rewrite reports are legacy corpus v1 until re-run with an LLM.
- What becomes harder later: adding real PDFs requires a real corpus builder and question
  writer; product names will not be unique per document there.

## Revisit trigger

Reopen when real (non-synthetic) policy PDFs are ingested, or when a user question set without
explicit document/product names is available.
