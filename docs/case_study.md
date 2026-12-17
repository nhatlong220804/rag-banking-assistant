# Case study — building a verifiable policy assistant

This is the short, reviewer-oriented story of the project. The measured evidence lives in
[`reports/`](../reports/README.md); interfaces and failure modes live in the
[design doc](design/001-ingestion-retrieval.md).

## Problem and constraints

Bank staff need quick answers about policy documents, but a compliance answer is only useful
if it points at the supporting page and refuses when the corpus does not contain the answer.
The project was built solo, on a laptop without a GPU, with no paid API in the default path:

- 61 synthetic Vietnamese policy PDFs (247 pages), generated to include repeated headers,
  fee tables, a second version of some policies, and one adversarial document.
- 130-question golden set: 120 answerable (58 named-doc / 62 unnamed; 48 amount / 72 day
  questions) and 10 unanswerable.
- p95 latency target: 3 s non-streaming. Default path must run offline.

## What was built

1. **Ingestion**: pymupdf parsing, repeated header/footer removal, fixed-600/80 chunks with
   `{doc_id}:p{page}:c{index}` citation ids.
2. **Retrieval**: BM25 + multilingual dense embeddings fused with RRF; routing sends document
   ids and quoted phrases to BM25 and paraphrase questions to hybrid; questions that name a
   document id are filtered to that document before ranking (ADR 006).
3. **Answering**: an extractive answerer (default, cannot hallucinate) and an optional grounded
   answerer that must cite a chunk which was in the retrieved context.
4. **Serving**: FastAPI `/chat`, `/chat/stream`, `/health`; Docker image with the corpus built
   at image-build time.
5. **Production plumbing**: injection filter, PII redaction, 500-char cap, in-memory rate
   limiter, normalized-query cache, JSONL traces with retrieval scores and cost, and a
   runbook.
6. **Evaluation**: golden set, retrieval ablation, embedding benchmark, citation/refusal
   metrics, a local-LLM grounded eval, load test, and a CI regression gate.

## Measured results

| Question | Answer | Evidence |
|---|---|---|
| Does hybrid + routing beat either retriever? | routed + doc-id filter: **0.983 named / 0.806 unnamed**, MRR 0.701 | [m1](../reports/m1-retrieval.md), [ADR 006](adr/006-doc-id-filter.md) |
| Does the reranker help enough? | positive on a 30-question subset, but **not adopted**: ~0.4 s/pair on CPU (~4 s/query) | [m1](../reports/m1-retrieval.md), [ADR 003](adr/003-hybrid-rerank.md) |
| Does query rewriting help? | **no recall gain** on the subset; multi-query MRR flat, HyDE lower; not adopted | [rewrite](../reports/rewrite.md), [ADR 005](adr/005-query-rewrite.md) |
| Which embedding model? | MiniLM-L12-v2: **0.806 unnamed recall**, MRR 0.701, 29.9 ms/query | [embedding benchmark](../reports/embedding_benchmark.md), [ADR 002](adr/002-embedding-model.md) |
| Can the system refuse? | extractive refusal **0.60**; grounded refusal **10/10** on unanswerable questions | [m2](../reports/m2-answer.md), [m3](../reports/m3-grounded.md) |
| Are citations real? | extractive precision 0.592, grounded 0.599; top-1 citation and ambiguous templated questions cap it | [m2](../reports/m2-answer.md), [m3](../reports/m3-grounded.md) |
| Is it fast? | p95 **73.9 ms** at 20 concurrent, **106.1 ms** at 50, 0 errors (guardrail raised) | [load test](../reports/load_test.md) |
| Is it tested in CI? | 100 tests + lint + retrieval gate (baseline 0.8333, floor 0.80) | [test plan](test_plan.md), [ci](../reports/ci_eval.md) |

## Decisions and trade-offs

| Decision | Alternative rejected | Why |
|---|---|---|
| Fixed-600/80 chunks | heading-aware; 300/40 | Best routed recall and MRR after the Unicode rebuild; heading lost 0.17 named recall |
| Multilingual MiniLM via fastembed | potion (faster), mpnet (larger) | Best unnamed recall/MRR; local, $0 API cost; ~30 ms/query |
| Routed retrieval (BM25 ids, hybrid otherwise) | BM25 only, dense only, unconditional hybrid | Each single mode fails one half of the golden set |
| Filter candidates to the named `doc_id` | Routing alone | Named recall 0.810 → 0.983, MRR 0.628 → 0.701; implements the planned metadata filter |
| Reranker off by default | adopt cross-encoder | ~4 s/query on CPU breaks the latency target; measured, documented |
| Query rewriting off by default | multi-query, HyDE | No recall gain on the measured subset; +2.8 s and one LLM call |
| Citation guard in code | prompt-only citation instruction | A model that hallucinates cannot ship an uncited answer |
| Validation before SSE streaming | raw token streaming | The citation guard needs the full answer before release |

## Bugs found by measuring

1. **Vietnamese text was corrupted inside the PDFs.** The corpus builder used Helvetica,
   which replaced `đ`, `ồ`, `ộ`, ... with `?`. The amount regex then found zero amount facts.
   Fixed by generating PDFs with a Unicode TTF (Segoe UI/Arial on Windows, DejaVu in Docker
   and CI) and rebuilding corpus, golden set, and every report.
2. **Retrieval was graded against the wrong chunking.** Gold chunk ids came from heading
   chunks, but evaluation also ran on fixed chunks; ids can name different spans. Replaced id
   equality with `support_ids(answer_hint, doc match)` and re-measured every retrieval number.
3. **The load test looked like a failure.** 70–100% "errors" were 429s from the rate limiter,
   not server errors. The load test now reports rate-limited and server errors separately and
   makes the limiter configurable.

These are in the [bug log](bug_log.md) with evidence and fixes.

## What I would do next

- Collect 30 human labels and compute judge–human Cohen's kappa before trusting faithfulness.
- Create a real (non-templated) question set and reserve a held-out slice **before** tuning.
- Measure a GPU/faster reranker; if it fits the latency budget, it may lift citation precision.
- Move cache and rate limiting to a shared store for multiple workers.
- Add document-level access control and authentication before any non-demo deployment.

## Interview talking points

- Why hybrid + routing? Dense wins paraphrase but cannot match document ids; BM25 wins exact
  ids but misses paraphrases; routing keeps both halves.
- Why did the reranker lose? It improved a small named-doc subset but cost ~4 s/query on CPU;
  the measured trade-off did not clear the 3 s p95 target.
- How do you know the citations are real? The answerer must cite a chunk that exists in the
  retrieved context; evaluation checks whether that chunk contains the answer value.
- How do you know the eval is not fooling you? We split named/unnamed questions, added a
  post-hoc held-out split, measured a reranker and two rewriters that did **not** help, and
  re-ran everything after finding a data-corruption and a grading bug.
