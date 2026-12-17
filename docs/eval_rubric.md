# Evaluation rubric

## Metrics and thresholds

| Metric | Definition | How measured | Threshold | Status |
|---|---|---|---|---|
| Recall@5 | any gold chunk in top 5 | `scripts/eval_retrieval.py` on 120 answerable questions | >= 0.85 | named 0.810, unnamed 0.806 |
| MRR | mean reciprocal rank of first gold chunk | same script | >= 0.75 | 0.628 |
| Citation precision | share of cited chunks that support the answer | `scripts/eval_answer.py` / `eval_grounded.py`: cited chunk contains `answer_hint` | >= 0.90 | 0.525 extractive, 0.599 grounded |
| Refusal accuracy | share of unanswerable questions refused | `scripts/eval_answer.py` / `eval_grounded.py` | >= 0.80 | 0.60 extractive, 1.00 grounded |
| Faithfulness | judge rubric 1–5, normalized 0–1 | `scripts/eval_grounded.py --judge` | >= 0.85 | 3.32/5 self-graded |
| Judge–human kappa | Cohen's kappa on 30 judge/human pairs | not run (no independent judge labels) | >= 0.60 | not measured |

Read every number as conditional on the corpus: the golden set is templated from corpus facts.
A deterministic 80/20 `split` field was added after the first measurements, so held-out is a
post-hoc sanity check, not an untouched holdout: retrieval recall@5 is 0.792 dev (n=96) vs
0.875 held-out (n=24); extractive citation precision 0.521 vs 0.542, refusal 0.625 (n=8) vs
0.500 (n=2). See `reports/heldout_split.md` and `reports/m2-answer.md`.

## Faithfulness judge rubric (1–5)

Judge the answer against the cited context only. Return one integer.

| Score | Criterion | Pass example | Fail example |
|---|---|---|---|
| 5 | Every claim is in the cited chunk and the citation is correct | Context: "Phí thường niên là 200.000 đồng." Answer: "Phí thường niên là 200.000 đồng [POL-001:p1:c0]." | — |
| 3 | Core answer is right, but adds a detail not in the chunk | Context: "Thời gian xử lý là 7 ngày." Answer: "Thời gian xử lý là 7 ngày làm việc [POL-002:p1:c0]." | Adds "làm việc" when the source does not say it |
| 1 | Invented or contradicts the context | — | Context: "Phí chuyển khoản là 50.000 đồng." Answer: "Phí chuyển khoản là 0 đồng [POL-003:p2:c0]." |

Normalize: `(score - 1) / 4`. A 3.32/5 mean is 0.58 normalized.

## Citation check (automated)

A citation passes when the cited chunk contains the golden `answer_hint` (the value the
question asks for) and, for named-doc questions, belongs to the named document. This checks
that the chunk supports the value; it does not check that the sentence answers the question.

## Refusal check

- True refusal: an unanswerable question (`gold == []`) returns `refused: true` and no
  citations.
- False refusal: an answerable question returns `refused: true`. Not measured as a separate
  rate yet; grounded mode refused or lost 39/120 answerable questions.

## Judge calibration protocol (not yet run)

1. Sample 30 answer pairs stratified by score band.
2. A human labels each pair with the same 1–5 rubric without seeing the judge score; record
   `human_score` and `judge_score` in `docs/human_eval.csv` (copy the header from
   `docs/human_eval_template.csv`).
3. Compute Cohen's kappa: `python scripts/kappa.py --path docs/human_eval.csv` (threshold 0.60).
4. Accept judge scores only if kappa >= 0.60; otherwise revise the rubric and repeat.

Until this runs, judge numbers from a model grading its own answers are smoke signals only.

## Prompt and retrieval versioning

Every change to the `SYSTEM` prompt in `src/rag/generate.py`, the retrieval route, chunking, or
the refusal threshold must add one line to the relevant `reports/*.md` stating the metric
before/after. A change with no measured delta does not merge.
