# Case study — building a verifiable policy assistant

This is the short, reviewer-oriented story of the project. The measured evidence lives in
[`reports/`](../reports/README.md); interfaces and failure modes live in the
[design doc](design/001-ingestion-retrieval.md).

## Problem and constraints

Bank staff need quick answers about policy documents, but a compliance answer is only useful
if it points at the supporting page and refuses when the corpus does not contain the answer.
The project was built solo, on a laptop without a GPU, with no paid API in the default path:

- 61 synthetic Vietnamese policy PDFs (244 pages): 60 unique products (5 bases x 12 tiers),
  one fee/limit/income/duration value per document, repeated headers, fee tables, two
  versions of some policies, and one adversarial document.
- 150-question golden set v2: 120 answerable (60 named-doc, 60 unnamed product-named; six
  fact families — fee, limit, income, process, return, dispute — 20 each) and 30 unanswerable.
- p95 latency target: 3 s non-streaming. Default path must run offline.

## What was built

1. **Ingestion**: pymupdf parsing, header/footer removal that inspects only the first 2 and
   last 1 non-empty lines (so repeated body paragraphs survive), fixed-600/80 chunks with
   `{doc_id}:p{page}:c{index}` citation ids and product metadata from the manifest.
2. **Retrieval**: BM25 + multilingual dense embeddings fused by per-query min-max
   normalisation (BM25 0.6 / dense 0.4); routing sends document ids and quoted phrases to
   BM25 and paraphrase questions to hybrid. Questions naming a `POL-xxx` id or an exact
   product name are filtered to that document before ranking.
3. **Answering**: an extractive answerer (default, cannot hallucinate) that selects the
   best-matching sentence with the requested unit (`ngày` / `đồng`), and an optional grounded
   answerer that must cite a chunk which was in the retrieved context.
4. **Refusal**: an entity gate refuses questions naming no indexed document/product (base
   product-only questions are ambiguous across twelve variants), followed by a lexical
   overlap threshold of 0.3.
5. **Serving**: FastAPI `/chat`, `/chat/stream`, `/health`; Docker image with the corpus built
   at image-build time.
6. **Production plumbing**: injection filter, PII redaction, 500-char cap, in-memory rate
   limiter, normalized-query cache, JSONL traces with retrieval scores and cost, runbook.
7. **Evaluation**: golden v2 builder, retrieval/fusion/monotonic-filter ablations, embedding
   benchmark, citation/refusal metrics, held-out split report, load test, CI regression gate,
   and a 30-item human-eval CSV for judge calibration.

## Measured results

| Question | Answer | Evidence |
|---|---|---|
| Does hybrid + routing + metadata filter retrieve the evidence? | routed + filter: **1.000 named / 1.000 unnamed**, MRR **0.820**; without filter 0.600 / 0.900, MRR 0.685 | [m1](../reports/m1-retrieval.md), [ADR 006](adr/006-doc-id-filter.md), [ADR 008](adr/008-fusion-product-filter.md) |
| Why min-max weighted fusion? | on the 60 unnamed questions: RRF60 recall 0.883 / MRR 0.755 vs min-max 0.6/0.4 recall 0.900 / MRR 0.823 | [ADR 008](adr/008-fusion-product-filter.md) |
| Does the reranker help enough? | subset 1.000 / 1.000, MRR 0.888 (n=30) but **not adopted**: ~0.4 s/pair on CPU (~4 s/query) | [m1](../reports/m1-retrieval.md), [ADR 003](adr/003-hybrid-rerank.md) |
| Does query rewriting help? | legacy corpus v1: no recall gain on the subset; needs an LLM to re-run | [rewrite](../reports/rewrite.md), [ADR 005](adr/005-query-rewrite.md) |
| Which embedding model? | all tie at 1.000 recall; MiniLM MRR 0.820, 35.3 ms/query vs potion 0.804 / 2.1 ms, mpnet 0.811 / 104.6 ms | [embedding benchmark](../reports/embedding_benchmark.md), [ADR 002](adr/002-embedding-model.md) |
| Can the system refuse? | extractive refusal **1.00** on 30 unanswerable, share answered **1.000**; grounded 10/10 is legacy | [m2](../reports/m2-answer.md), [ADR 004](adr/004-refusal-policy.md) |
| Are citations real? | extractive precision **0.975**; grounded 0.599 is legacy corpus v1 | [m2](../reports/m2-answer.md), [m3](../reports/m3-grounded.md) |
| Is it fast? | p95 **586.2 ms** at 20 concurrent, **411.4 ms** at 50, 0 errors (limiter raised) | [load test](../reports/load_test.md) |
| Is it tested in CI? | 119 tests + lint + retrieval gate (baseline 1.0000, floor 0.95) | [test plan](test_plan.md), [ci](../reports/ci_eval.md) |

## Decisions and trade-offs

| Decision | Alternative rejected | Why |
|---|---|---|
| Golden set v2 with unique products and one value per fact family | section-aware lenient grading of v1 | v1 questions were ambiguous within a document; lenient grading returned trivially 1.0 |
| Fixed-600/80 chunks | heading-aware; 300/40 | Best routed MRR (0.820) on golden v2 |
| Multilingual MiniLM via fastembed | potion (faster), mpnet (larger) | Best MRR after the metadata filter; local, $0 API cost |
| Min-max weighted fusion (BM25 0.6 / dense 0.4) | equal-weight RRF k=60 | Higher unnamed MRR (0.823 vs 0.755) after the corpus rebuild |
| Filter candidates to named `doc_id` or exact product name | routing alone | Named/unnamed recall 0.600/0.900 -> 1.000/1.000; MRR 0.685 -> 0.820 |
| Entity gate + overlap refusal | overlap threshold alone | Out-of-scope questions shared enough boilerplate to pass overlap .3; entity gate refuses them (1.00 on 30) |
| Citation guard in code | prompt-only citation instruction | A model that hallucinates cannot ship an uncited answer |
| Validation before SSE streaming | raw token streaming | The citation guard needs the full answer before release |

## Bugs found by measuring

1. **Vietnamese text was corrupted inside the PDFs.** Helvetica replaced diacritics with `?`.
   Fixed with a Unicode TTF; rebuilt corpus, golden set and every report.
2. **Retrieval was graded against the wrong chunking.** Gold chunk ids came from a different
   chunking config; replaced with text-span support grading.
3. **The load test looked like a failure.** 70–100% "errors" were 429s from the rate limiter;
   the load test now reports rate-limited and server errors separately.
4. **Repeated body paragraphs were mistaken for page furniture.** Per-document fixed values
   made fee/duration sentences repeat across pages, and the old repeated-line cleaner removed
   them; now only the first 2 and last 1 non-empty lines are considered furniture.
5. **V1 golden questions were ambiguous and graded substring-wise.** `1` matched `10`; a
   section could contain several random values. Golden v2 fixes uniqueness and grading.

These are in the [bug log](bug_log.md).

## What I would do next

- Fill `human_score` in `docs/human_eval.csv` and compute judge–human Cohen's kappa.
- Re-run grounded generation and rewrite ablation on corpus v2 with an LLM.
- Add real (non-templated) policy PDFs and user questions; tune the entity gate to allow
  base-product questions with an explicit disambiguation reply.
- Measure a faster reranker; move cache and rate limiting to a shared store; add auth and
  document-level ACL before non-demo deployment.

## Interview talking points

- Why hybrid + routing + metadata filter? Dense wins paraphrase, BM25 wins document ids;
  filtering to the identified document removes cross-document template collisions.
- Why did v1 metrics look bad, and what did you change? Diagnosed ambiguity and substring
  grading, rebuilt the corpus/golden set, added ablations and re-measured honestly.
- How do you know the citations are real? The answerer must cite a chunk in the target
  document containing the family cue and exact whole fact; evaluation checks the same.
- How do you know the eval is not fooling you? The golden v2 set names the document/product,
  so the metadata filter makes retrieval near-exact; the no-filter ablation (0.600/0.900) and
  the templated-question limitation are reported alongside the headline numbers.
- What remains weak? Grounded/rewrite reports are legacy corpus v1 until an LLM reruns them;
  kappa is not measured until a human labels 30 rows.
