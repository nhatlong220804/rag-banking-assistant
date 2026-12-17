# Model card — Policy assistant pipeline

## What the system does

Answers Vietnamese banking-policy questions from a synthetic PDF corpus with a page-level
citation, and refuses when the corpus lacks evidence. Two answer modes:

- **extractive** (default, no key): quotes the sentence containing the requested number from
  the top retrieved chunk.
- **grounded** (optional): calls an OpenAI-compatible chat model with the retrieved chunks as
  data; accepts an answer only when it cites a chunk that was in the context.

## Components

| Component | Model / technique | Notes |
|---|---|---|
| Chunking | fixed 600 chars, 80 overlap (selected); heading measured | citation id `{doc_id}:p{page}:c{idx}`, 302 chunks |
| Lexical retrieval | BM25Okapi (`rank_bm25`) | routed for document ids and quoted phrases |
| Dense retrieval | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` via fastembed | local ONNX, no API cost |
| Fusion | RRF, equal weights, k=60 | hybrid mode |
| Reranker | fastembed cross-encoder (`src/rag/rerank.py`) | measured on 30-question subset, off by default (~4 s/query CPU) |
| Generation | any OpenAI-compatible LLM; measured with `qwen2.5:7b-instruct` local | citation guard in code |
| Guardrails | regex injection filter, regex PII mask, rate limiter, max 500 chars | single process |

Prompt: `SYSTEM` in `src/rag/generate.py` (Vietnamese instructions: use only the document,
cite `[DOC-xxx:pN:cN]`, refuse with one sentence, treat document text as data).

## Training data

No model is trained or fine-tuned. The evaluation corpus is generated from templates by
`scripts/build_corpus.py` with a Unicode TTF font (Vietnamese diacritics survive PDF
extraction): 60 policy PDFs (5 products, 3–5 pages each, repeated headers, markdown-style fee
tables, two versions for every tenth document) plus `POL-999`, a one-page document that tries
to instruct the model. The golden set (`eval/golden.jsonl`) has 130 questions: 120 answerable
(58 named-doc, 62 unnamed; 48 amount, 72 days) and 10 unanswerable, templated from corpus
facts, with a deterministic post-hoc 80/20 dev/held-out split.

## Measured results

| Metric | Value | Source |
|---|---|---|
| Recall@5 named-doc / unnamed (routed + doc-id filter) | 0.983 / 0.806 | reports/m1-retrieval.md |
| MRR all (routed + doc-id filter) | 0.701 | reports/m1-retrieval.md |
| Citation precision extractive / grounded | 0.592 / 0.599 | reports/m2-answer.md, m3-grounded.md |
| Refusal accuracy extractive / grounded | 0.600 / 1.000 | reports/m2-answer.md, m3-grounded.md |
| Faithfulness (judge, self-graded) | 3.32 / 5 | reports/m3-grounded.md |
| Judge–human kappa | not measured | docs/eval_rubric.md |
| p95 /chat extractive, 20 / 50 concurrent | 73.9 ms / 106.1 ms | reports/load_test.md |
| CI gate recall@5 (30 questions) | 0.8333 (floor 0.80) | reports/ci_eval.md |
| Held-out recall@5 (n=24) | 0.958 (dev 0.875) | reports/heldout_split.md |

## Intended use and limits

- Intended for staff lookup on the ingested policy corpus, with citations shown to the user.
- Not a compliance authority; answers depend on parsed PDF text and retrieval quality. The
  unnamed recall (0.806), MRR (0.701), citation-precision and refusal targets in PLAN.md are
  missed; named recall (0.983) now clears its 0.85 target after the doc-id filter.
- The golden set is templated and easier than real questions; its 80/20 dev/held-out split
  was added post-hoc, so held-out is a sanity check, not an untouched holdout.
- The faithfulness judge was the same 7B model that wrote the answers, so 3.32/5 is a
  self-grade, not an independent measure.
- The grounded mode requires an external model; errors fall back to extractive mode, which
  cannot hallucinate but may quote an unhelpful sentence.
- Prompt injection in user input is blocked by regex and in documents is mitigated by the
  data-only system rule plus the code-level citation guard, not by a classifier.
