# Evaluation rubric

## Metrics and thresholds

Measured on golden set v2 (150 questions: 120 answerable, 30 unanswerable) and corpus v2
(61 PDFs, 244 pages), see `reports/README.md`.

| Metric | Definition | How measured | Threshold | Status |
|---|---|---|---|---|
| Recall@5 | any supporting chunk in top 5 | `scripts/eval_retrieval.py` on 120 answerable questions | >= 0.85 | named 1.000, unnamed 1.000 |
| MRR | mean reciprocal rank of first supporting chunk | same script | >= 0.75 | 0.8196 |
| Citation precision | share of cited chunks that support the answer | `scripts/eval_answer.py`: cited chunk belongs to the target document, contains the fact-family cue and the exact value as a whole fact | >= 0.90 | 0.975 extractive; grounded 0.599 is legacy corpus v1 |
| Refusal accuracy | share of unanswerable questions refused | `scripts/eval_answer.py` / `eval_grounded.py` | >= 0.80 | 1.00 extractive (n=30); grounded 1.00 is legacy |
| Faithfulness | judge rubric 1–5, normalized 0–1 | `scripts/eval_grounded.py --judge` | >= 0.85 | 3.32/5 self-graded, legacy corpus v1 |
| Judge–human kappa | Cohen's kappa on 30 judge/human pairs | `scripts/make_human_eval.py`, then `scripts/kappa.py` | >= 0.60 | not measured; 30-item CSV prepared |

Read every number as conditional on the corpus: golden set v2 removes the v1 ambiguity by
giving each document one unique product name and one fee/limit/income/duration value, with
six fact families (fee, limit, income, process, return, dispute). Because a question names
either the document id or the exact product name, retrieval can filter to one document; the
`routed-no-filter` row in `reports/m1-retrieval.md` is the ablation. A deterministic 80/20
`split` field is post-hoc: tuning uses the full set, so held-out is a sanity check.
Retrieval recall@5 is 1.000 dev / 1.000 held-out (n=93 / 27); extractive citation precision
0.978 vs 0.963, refusal 1.000 vs 1.000. See `reports/heldout_split.md` and
`reports/m2-answer.md`.

## Faithfulness judge rubric (1–5)

Judge the answer against the cited context only. Return one integer.

| Score | Criterion | Pass example | Fail example |
|---|---|---|---|
| 5 | Every claim is in the cited chunk and the citation is correct | Context: "Phí thường niên là 200.000 đồng." Answer: "Phí thường niên là 200.000 đồng [POL-001:p1:c0]." | — |
| 3 | Core answer is right, but adds a detail not in the chunk | Context: "Thời gian xử lý là 7 ngày." Answer: "Thời gian xử lý là 7 ngày làm việc [POL-002:p1:c0]." | Adds "làm việc" when the source does not say it |
| 1 | Invented or contradicts the context | — | Context: "Phí chuyển khoản là 50.000 đồng." Answer: "Phí chuyển khoản là 0 đồng [POL-003:p2:c0]." |

Normalize: `(score - 1) / 4`. A 3.32/5 mean is 0.58 normalized.

## Citation check (automated)

A citation passes when the cited chunk belongs to the target document (`row.doc_id`), contains
the fact-family cue (e.g. "Mức phí áp dụng cho" for fee, "Thời gian xử lý tối đa" for
process) and states the value as a whole fact (`1 ngày` does not match `10 ngày`; amounts
carry `đồng`). This checks evidence grounding and fact identity; it does not judge prose.

## Refusal check

- True refusal: an unanswerable question (`gold == []`) returns `refused: true` and no
  citations.
- Entity gate: when chunks carry product metadata, a question that names neither an indexed
  document id nor an exact product name is refused, because twelve variants can share a base
  product name with different values. Base-product-only questions are therefore refused by
  design on this corpus.
- False refusal: share answered on 120 answerable questions is 1.000; refusal on the 30
  unanswerable questions is 1.000 (`reports/m2-answer.md`). The golden unanswerable set is
  the same one used to tune the threshold, so this is optimistic.

## Judge calibration protocol

1. `python scripts/make_human_eval.py` writes 30 stratified samples to `docs/human_eval.csv`
   (question, answer, citations, context, `judge_score`, blank `human_score`). Without an LLM
   the judge is the deterministic `rule_faithfulness` stand-in in `src/rag/human_eval.py`
   (currently 29 fives and 1 three); with `LLM_BASE_URL`/`LLM_API_KEY`/`LLM_MODEL` set it
   uses grounded answers and the model judge.
2. A person fills `human_score` (1–5) without looking at `judge_score`.
3. `python scripts/kappa.py --path docs/human_eval.csv` computes Cohen's kappa (threshold 0.60).
4. Accept judge scores only if kappa >= 0.60; otherwise revise the rubric and repeat.

Until a person fills the column, judge numbers are calibration candidates only.

## Prompt and retrieval versioning

Every change to the `SYSTEM` prompt in `src/rag/generate.py`, the retrieval route, chunking, or
the refusal threshold must add one line to the relevant `reports/*.md` stating the metric
before/after. A change with no measured delta does not merge.
