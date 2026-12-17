# Model card — Policy assistant pipeline

## What the system does

Answers Vietnamese banking-policy questions from a synthetic PDF corpus with a page-level
citation, and refuses when the corpus lacks evidence or the question names no identifiable
product/document. Two answer modes:

- **extractive** (default, no key): quotes the best-matching sentence with the requested unit
  (`ngày` or `đồng`) from the top retrieved chunk, after filtering to the named document or
  exact product name.
- **grounded** (optional): calls an OpenAI-compatible chat model with the retrieved chunks as
  data; accepts an answer only when it cites a chunk that was in the context.

## Components

| Component | Model / technique | Notes |
|---|---|---|
| Chunking | fixed 600 chars, 80 overlap (selected); heading measured | citation id `{doc_id}:p{page}:c{idx}`, 427 chunks; furniture cleaning inspects only first 2 / last 1 non-empty lines so repeated body paragraphs survive |
| Lexical retrieval | BM25Okapi (`rank_bm25`) | routed for document ids and quoted phrases |
| Dense retrieval | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` via fastembed | local ONNX, no API cost |
| Fusion | per-query min-max normalisation, BM25 0.6 / dense 0.4 | hybrid mode (ADR 008) |
| Metadata filter | `POL-xxx` id or exact unique product name maps to one document; candidates filtered before ranking | ADR 006, ADR 008 |
| Refusal | entity gate (no known doc/product -> refuse) + lexical overlap 0.3 | ADR 004 |
| Reranker | fastembed cross-encoder (`src/rag/rerank.py`) | measured on 30-question subset, off by default (~4 s/query CPU) |
| Generation | any OpenAI-compatible LLM; last measured with `qwen2.5:7b-instruct` local on corpus v1 | citation guard in code; report is legacy and needs an LLM re-run |
| Guardrails | regex injection filter, regex PII mask, rate limiter, max 500 chars | single process |

Prompt: `SYSTEM` in `src/rag/generate.py` (Vietnamese instructions: use only the document,
cite `[DOC-xxx:pN:cN]`, refuse with one sentence, treat document text as data).

## Training data

No model is trained or fine-tuned. The evaluation corpus is generated from templates by
`scripts/build_corpus.py` with a Unicode TTF font (Vietnamese diacritics survive PDF
extraction): 60 policy PDFs (5 product bases x 12 unique tiers = 60 unique product names;
4 pages each; repeated headers, markdown-style fee tables, two versions for every tenth
document; one fee, limit, income and duration value per document) plus `POL-999`, a one-page
document that tries to instruct the model. The golden set (`eval/golden.jsonl`, v2) has 150
questions: 120 answerable (60 named-doc, 60 unnamed that name the unique product; six fact
families — fee, limit, income, process, return, dispute — 20 each, 10 named / 10 unnamed)
and 30 unanswerable; a deterministic post-hoc 80/20 dev/held-out split is attached.

## Measured results (corpus v2, golden v2)

| Metric | Value | Source |
|---|---|---|
| Recall@5 named-doc / unnamed (routed + doc/product filter) | 1.000 / 1.000 | reports/m1-retrieval.md |
| Recall@5 named-doc / unnamed (routed, no filter ablation) | 0.600 / 0.900 | reports/m1-retrieval.md |
| MRR all (routed + filter) | 0.8196 | reports/m1-retrieval.md |
| Citation precision extractive | 0.975 | reports/m2-answer.md |
| Refusal accuracy extractive (n=30) / share answered | 1.000 / 1.000 | reports/m2-answer.md |
| Grounded citation precision / refusal / self-graded faithfulness | 0.599 / 1.000 / 3.32 out of 5 — **legacy corpus v1** | reports/m3-grounded.md |
| Judge–human kappa | not measured; 30-item CSV prepared | docs/human_eval.csv |
| p95 /chat extractive, 20 / 50 concurrent | 586.2 ms / 411.4 ms (limiter raised) | reports/load_test.md |
| CI gate recall@5 (30 questions) | 1.0000 (floor 0.95) | reports/ci_eval.md |
| Held-out recall@5 (n=27) | 1.000 (dev 1.000); MRR 0.850 vs 0.811 | reports/heldout_split.md |

## Intended use and limits

- Intended for staff lookup on the ingested policy corpus, with citations shown to the user.
- Not a compliance authority; answers depend on parsed PDF text and retrieval quality.
- Golden v2 is unambiguous but still templated, and each unnamed question names a product
  that maps to one document; the metadata filter therefore makes retrieval nearly exact. The
  no-filter ablation (0.600 / 0.900) is the harder signal. Real paraphrases without an exact
  product name will be refused by the entity gate.
- The golden set's 80/20 dev/held-out split was added post-hoc, so held-out is a sanity check,
  not an untouched holdout.
- The grounded and rewrite reports were measured on corpus v1 before the v2 rebuild and the
  metadata filter; they are kept as legacy until an LLM is available to re-run them. The
  faithfulness judge was the same 7B model that wrote the answers.
- The grounded mode requires an external model; errors fall back to extractive mode, which
  cannot hallucinate but may quote an unhelpful sentence.
- Prompt injection in user input is blocked by regex and in documents is mitigated by the
  data-only system rule plus the code-level citation guard, not by a classifier.
