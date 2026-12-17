# ADR 004 — Refusal policy

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

The system must refuse out-of-scope questions instead of inventing an answer. RRF scores are
not comparable across retrieval modes (BM25 returns 0 when a term appears in every chunk), so
a single score threshold does not work. Two paths exist: extractive (no LLM) and grounded
(LLM + citation guard). Measured (`reports/m2-answer.md`, `reports/m3-grounded.md`):

| Setting | Share answered | Citation precision | Refusal accuracy (10 unanswerable) |
|---|---|---|---|
| extractive, min_overlap 0.1 | 1.000 | 0.592 | 0.000 |
| extractive, min_overlap 0.2 | 1.000 | 0.592 | 0.200 |
| extractive, min_overlap 0.3 | 1.000 | 0.592 | 0.600 |
| grounded, local 7B model | 81/120 answered | 0.599 | 1.000 (10/10) |

The grounded row was measured before the doc-id filter (ADR 006); the extractive rows
include it.

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| Retrieval score threshold | Simple | Scores not comparable across bm25/hybrid/dense modes | Rejected on measurement |
| Lexical overlap threshold 0.1 | High coverage | Refusal 0.00 | Too permissive |
| Lexical overlap threshold 0.2 | Refuses 0.20 of unanswerable, answers 1.00 of answerable | Tuned on the same 10 questions | Too weak after clean-text re-measurement |
| Lexical overlap threshold 0.3 | Refuses 0.60 of unanswerable, answers 1.00 of answerable | Still tuned on the same 10 questions | **Chosen for extractive** |
| Model self-refusal (grounded) | Refused 10/10 unanswerable | Depends on the model's judgement; 33% of answerable were refused/unusable on a 7B model | Used together with, not instead of, code checks |

## Decision

- Extractive path: refuse when the fraction of non-stopword question tokens present in the
  top chunk is below 0.3.
- Grounded path: accept an answer only if it cites at least one chunk id that was in the
  retrieved context; otherwise refuse (`answer had no valid citation`). A model refusal is
  passed through. The system prompt also tells the model to refuse when the context lacks the
  answer.

## Consequences

- Positive: no hallucination is possible on the extractive path; even a hallucinating 7B
  model cannot ship an uncited answer on the grounded path (grounded refusal was 10/10).
- Negative (accepted trade-off): grounded mode lost 39/120 answerable questions (refused or
  uncited); extractive refusal is 0.60, below the 0.80 target, and the threshold was tuned
  on the same 10 questions it is graded on.
- What becomes harder later: a second unanswerable set is needed before claiming a
  production refusal rate; false-refusal rate on answerable questions is not measured.

## Revisit trigger

Reopen if refusal accuracy on fresh out-of-scope questions falls below 0.80, or if false
refusals on answerable questions exceed 15%.
