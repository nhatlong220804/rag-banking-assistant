# 001 — Ingestion, retrieval, grounded answers

| Field | Value |
|---|---|
| Author | Nguyen Hong Nhat Long |
| Date | 2026-12-17 |
| Status | approved |
| Project | P2 |
| Related ADRs | docs/adr/001-chunking.md, 002-embedding-model.md, 003-hybrid-rerank.md, 004-refusal-policy.md, 005-query-rewrite.md |
| Measured results | reports/m1-retrieval.md, reports/m2-answer.md, reports/m3-grounded.md, reports/embedding_benchmark.md, reports/rewrite.md, reports/load_test.md, reports/heldout_split.md |

## 1. Problem and why now

Staff answer policy questions from PDFs by hand, so answers are slow and hard to verify.
A compliance answer is only useful if it points at the page that supports it and refuses
when the corpus has no evidence. Retrieval quality decides whether generation has a chance,
so the first thing to fix is the path from PDF text to cited chunks.

## 2. Goals / non-goals

- Goal: answer policy questions with a page-level citation that exists in the retrieved
  context.
- Goal: refuse when evidence is weak, and refuse generated answers without a valid citation.
- Goal: run on a laptop with no API key (local embedding model, extractive fallback).
- Non-goal: fine-tune an LLM or embedding model.
- Non-goal: UI beyond FastAPI JSON endpoints.
- Non-goal: OCR of low-quality scans; the synthetic corpus is text PDFs.

## 3. Constraints (hard numbers)

| Constraint | Value | Source |
|---|---|---|
| Time box | solo project, milestone branches m1–m22 | PLAN.md |
| Budget | $0 API required for default path; optional OpenAI-compatible LLM | PLAN.md §2 |
| Latency target | p95 <= 3s non-streaming, <= 1.5s first token streaming | PLAN.md §1 |
| Data volume | 61 PDFs, 244 pages (60 templated + 1 adversarial), Unicode TTF text | reports/m1-retrieval.md |
| Golden set | v2: 150 questions = 120 answerable (60 named-doc, 60 unnamed product-named; six fact families x 20; 60 amount, 60 days) + 30 unanswerable | eval/golden.jsonl, ADR 007 |
| Team size | 1 | PLAN.md §2 |

## 4. Options considered

| Option | How it works | Why rejected / chosen | Evidence |
|---|---|---|---|
| Fixed 600/80 chunks | Cut every 600 chars, 80 overlap | **Chosen**: 1.000 named / 1.000 unnamed, MRR 0.8196 with routed + doc/product filter, 427 chunks | reports/m1-retrieval.md |
| Heading-aware 600/80 | Split on headings, then fixed windows | Routed: named 0.983, unnamed 1.000, MRR 0.817 | reports/m1-retrieval.md |
| Heading-aware 300/40 | Smaller sections, more chunks (745) | Routed named 0.950, unnamed 0.967, MRR 0.793 | reports/m1-retrieval.md |
| Dense only | Multilingual MiniLM embeddings | 0.617 unnamed recall / 0.117 named (weak id matching) | reports/m1-retrieval.md |
| BM25 only | Lexical retrieval | 0.600 named, 0.917 unnamed, MRR 0.649 | reports/m1-retrieval.md |
| Hybrid, min-max 0.6 BM25 / 0.4 dense | Per-query normalised weighted score fusion | 0.500 named / 0.900 unnamed, MRR 0.640; best unnamed MRR (0.823) | reports/m1-retrieval.md, ADR 008 |
| Routed + doc/product filter | Ids/quoted to BM25, else hybrid; filter to named doc id or exact product | **Chosen default**: 1.000 named, 1.000 unnamed, MRR 0.8196 (no-filter ablation 0.600 / 0.900, MRR 0.685) | reports/m1-retrieval.md, ADR 006, ADR 008 |
| Hybrid + cross-encoder rerank | Rerank pool 10 then keep 5 (30-question subset) | Subset named 1.000 / unnamed 1.000, MRR 0.888; ~0.4 s/pair on CPU | reports/m1-retrieval.md, ADR 003 |
| Qdrant dense index | External vector DB | Not needed for 427 chunks; replaced by in-memory index | see §10 |
| Multi-query rewrite | 3 LLM variants + RRF | legacy corpus v1: recall flat 0.95, MRR 0.756->0.752 on 20 questions, ~2.8 s/query | legacy, not default | reports/rewrite.md, ADR 005 |
| HyDE | LLM hypothetical answer + RRF | legacy corpus v1: recall flat 0.95, MRR 0.756->0.681, ~2.7 s/query | legacy, not adopted | reports/rewrite.md, ADR 005 |
| Golden v2 unique corpus + token-aware grading | One product/value per document, 6 families, 30 unanswerable | **Chosen**: removes v1 ambiguity; targets met but templated | reports/m1-retrieval.md, ADR 007 |

## 5. Design

### 5.1 Components

- `src/rag/ingest.py`: `read_corpus` parses PDFs with pymupdf, attaches manifest `product` to
  pages, and drops repeated header/footer lines (`clean_pages` inspects only the first 2 and
  last 1 non-empty lines so repeated body paragraphs survive).
- `src/rag/chunk.py`: fixed and heading-aware chunking into `Chunk` records (including
  `product`); fixed 600/80 is the selected default, heading keeps section labels for comparison.
- `src/rag/retrieve.py`: `HybridIndex` holds BM25 (`rank_bm25`) and dense vectors (numpy) and
  returns `Hit(chunk, score)` for `bm25`, `dense`, or `hybrid` (min-max normalised, BM25 0.6 /
  dense 0.4); `search(..., doc_id=...)` restricts candidates to one document before ranking.
- `src/rag/router.py`: `route(query)` returns `bm25` for document ids / quoted phrases, else
  `hybrid`; `doc_id(query)` extracts a `POL-xxx` id and `product_doc_id(query, products)`
  matches the longest exact product name for the metadata filter.
- `src/rag/answer.py`: `ExtractiveAnswerer` resolves the target document (id or exact product),
  applies the entity gate, then quotes the best-matching sentence with the requested unit
  (`ngày` / `đồng`); a lexical overlap guard (0.3) remains as a second refusal check.
- `src/rag/generate.py`: `GroundedAnswerer` applies the same entity gate, prompts an
  OpenAI-compatible LLM with the top chunks as data, and accepts only answers whose citations
  exist in the retrieved context.
- `src/rag/golden.py`: v2 supporting-chunk lookup (target document + family cue + whole-fact
  value); `src/rag/human_eval.py`: deterministic rule-based judge for the 30-item sample.
- `src/agent/tools.py`: `search_policy` (answerer + cache) and `count_facts` (one parameterised
  SQLite query, no free-form SQL).
- `src/guardrails/`: injection filter, PII redaction, input length, in-memory rate limiter.
- `src/rag/cache.py`, `src/rag/trace.py`: normalized-query cache and JSONL request traces.
- `src/api/main.py`: FastAPI `/chat`, `/chat/stream`, and `/health`.

### 5.2 Interfaces

```text
POST /chat
Request:  {"question": str, 3..500 chars}
Response: {
  "answer": str,
  "citations": ["POL-001:p2:c0"],
  "tool": "search_policy" | "count_facts" | "guardrail",
  "refused": bool,
  "mode": "extractive" | "grounded" | "extractive_fallback" | "guardrail",
  "trace_id": str
}
Errors: 422 validation | 429 rate_limited | 503 corpus_not_loaded | 503 fact_database_missing

GET /health
Response: {status, chunks, documents, llm_configured,
           cache{hits,misses,size,hit_rate}, rate_limit{limit,window_seconds}, error}

POST /chat/stream
Request:  same as POST /chat
Response: text/event-stream
  event: meta  data: {trace_id, tool, refused, mode, citations}
  event: token data: {text}            # repeated, answer is validated before the first token
  event: done  data: {}
Errors: same as POST /chat (422/429/503 are plain JSON errors, not events)

Tools.search_policy(query: str, k: int = 5) -> {
  tool, answer, citations, scores: [[chunk_id, score]], refused, mode
}
Tools.count_facts(kind: "amount" | "days") -> {tool, kind, count}
```

`GroundedAnswerer.answer(question) -> Generated(text, citations, refused, reason, scores)`
and `ExtractiveAnswerer.answer(question) -> Answer(text, citations, refused, overlap, scores)`.

### 5.3 Data contract

- `Chunk`: `chunk_id = "{doc_id}:p{page}:c{index}"`, `doc_id: str`, `page: int` (1-based),
  `section: str`, `text: str`, `product: str` (from the manifest; empty when unavailable).
- Citation string: the `chunk_id` of a chunk present in the response context. A citation that
  is not in the retrieved set is rejected.
- `eval/golden.jsonl` item (v2): `question: str`, `gold: list[str]` (empty for unanswerable),
  `type: "amount" | "days" | "unanswerable"`, `family: "fee" | "limit" | "income" |
  "process" | "return" | "dispute" | "unanswerable"`,
  `subset: "named-doc" | "unnamed" | "unanswerable"`, `doc_id: str`, `product: str`,
  `answer_hint: str`, `section: str`, `split: "dev" | "held-out"`.
- `data/corpus/manifest.json` item: `doc_id`, `title`, `product`, `version`, `pages`, `path`,
  optional `note`.
- Trace record (`logs/traces.jsonl`, one JSON object per line): `trace_id`, `question`
  (PII-redacted), `tool`, `mode`, `refused`, `citations`, `scores`, `latency_ms`,
  `tokens_in`, `tokens_out`, `cost_usd`.
- Prompt version: `SYSTEM` in `src/rag/generate.py` is the single source; any prompt change
  must add a measured delta line to `reports/`.
- Budgets: grounded context is capped by `GroundedAnswerer(max_context_chars=4000)` and the
  model output by `LLM_MAX_TOKENS` (default 512). Only chunks actually included in the
  context are valid citations.

### 5.4 Failure modes

| Failure | Detected by | System behavior | User sees | Alert |
|---|---|---|---|---|
| Corpus missing or unreadable | exception in lifespan | `loaded=false`, state error kept | `/health` degraded; `/chat` 503 `corpus_not_loaded` | healthcheck status |
| No known document or product in question | entity gate (`doc_id` / `product_doc_id`) | answerer refuses without retrieval or LLM call | refusal text, `refused=true`, citations `[]` | trace refused=true |
| No retrieval hits | empty `hits` | answerer refuses without calling LLM | refusal text, `refused=true`, citations `[]` | trace refused=true |
| LLM refuses | reply starts with refusal text | `Generated(refused=true, reason="model refused")` | refusal text | trace |
| Answer has no valid citation | citation checked against retrieved ids | `Generated(refused=true, reason="answer had no valid citation")` | refusal text | trace |
| Prompt injection in question | regex filter before routing | blocked with `tool="guardrail"`, no tool call | blocked message, `refused=true` | trace tool=guardrail |
| Prompt injection inside a PDF | system rule treats document as data + citation guard | model cannot ship an uncited instruction | normal answer or refusal | trace |
| PII in question | regex redaction | masked before tool, cache, and trace | normal answer | n/a |
| Over-limit input | pydantic `max_length=500` | 422 validation error | 422 | n/a |
| Rate limit exceeded | sliding window per client host (30/60s) | 429, no tool call | 429 `rate_limited` | count of 429s |
| LLM API timeout or error | urllib raises | `Tools.search_policy` falls back to the extractive answerer | extractive answer, `mode="extractive_fallback"` | trace mode=extractive_fallback |
| `count_facts` missing DB | `FileNotFoundError` | 503 `fact_database_missing` | 503 | healthcheck / 5xx rate |

## 6. Rollout and rollback

- Run: `docker compose up --build` (corpus and SQLite DB are built into the image at build
  time by `scripts/build_corpus.py` and `scripts/build_sqlite.py`).
- Local: `make serve` / `.\task.ps1 serve`.
- Rollback: redeploy the previous image tag, or `git revert` the offending commit; the corpus
  is synthetic and regenerated at build time, so there is no stored data to migrate.

## 7. How we will know it works

| Metric | Definition | Measured on | Threshold | Where recorded |
|---|---|---|---|---|
| Recall@5, named doc | any supporting chunk in top 5 | 60 golden v2 questions | >= 0.85 | reports/m1-retrieval.md |
| Recall@5, unnamed | any supporting chunk in top 5 | 60 golden v2 questions | >= 0.85 | reports/m1-retrieval.md |
| MRR | mean reciprocal rank of first supporting chunk | 120 answerable | >= 0.75 | reports/m1-retrieval.md |
| Citation precision, extractive | cited chunk in target doc, with family cue and whole fact | 120 answerable | >= 0.90 | reports/m2-answer.md |
| Citation precision, grounded | same check | 120 answerable | >= 0.90 | reports/m3-grounded.md (legacy v1) |
| Refusal accuracy | unanswerable questions refused | 30 unanswerable | >= 0.80 | reports/m2-answer.md |
| Judge faithfulness | rubric 1–5, normalized | grounded answers | >= 0.85 | reports/m3-grounded.md (legacy v1) |
| Judge–human kappa | Cohen's kappa | 30 pairs | >= 0.60 | docs/human_eval.csv prepared, not labelled |
| p95 /chat latency | load test | 20 and 50 concurrent, 60 requests | <= 3000 ms | reports/load_test.md |
| Recall@5 held-out | routed + filter, top 5 | 27 held-out answerable questions | >= 0.85 | reports/heldout_split.md |

Measured on corpus v2 / golden v2: named recall 1.000, unnamed recall 1.000, MRR 0.8196
(`routed-no-filter` ablation: 0.600 named / 0.900 unnamed, MRR 0.685); citation precision
0.975 extractive; refusal 1.000 on 30 unanswerable with share answered 1.000; p95 586.2 ms
at 20 concurrent / 411.4 ms at 50 concurrent (0 errors, rate limiter raised for the test;
default guardrail is 30 req/60s). Held-out retrieval recall@5 is 1.000 (n=27) vs 1.000 dev
(n=93), MRR 0.850 vs 0.811. Grounded precision 0.599, grounded refusal 1.000 (n=10) and
self-graded faithfulness 3.32/5 are legacy corpus v1 until an LLM re-runs them. All v2
targets are met, but v2 is templated and every answerable question names an entity that the
metadata filter resolves to one document (`routed-no-filter` is the harder signal, ADR 007).

## 8. Risks

| Risk | Likelihood | Impact | Mitigation | Early signal |
|---|---|---|---|---|
| Golden v2 is templated and easier than real questions | high | metrics overstate accuracy | named/unnamed split, no-filter ablation, state the limit in every report | unnamed recall diverges on real questions |
| Questions name a unique product, so metadata filter resolves one document | high | recall/MRR look near-perfect | report `routed-no-filter` ablation (0.600/0.900) | real paraphrase questions without product names get refused |
| Refusal tuned on the same 30 unanswerable questions | medium | optimistic refusal accuracy | entity gate + sweep reported; 30 unanswerable instead of 10 | new unanswerable set shows lower refusal |
| Base-product questions are refused by the entity gate | medium | false refusal for generic user questions | documented in ADR 004; disambiguation flow is future work | users ask "thẻ tín dụng" without a tier |
| Judge is the same model that answered | high | self-grade is not independent | 30-item CSV prepared with a rule stand-in; fill human_score | kappa < 0.6 |
| Grounded/rewrite reports are legacy corpus v1 | high | stale numbers if read as current | legacy banner + reports/README notes | reviewer quotes old numbers |
| In-memory index rebuilds at every start | medium | slow cold start for larger corpus | fine at 427 chunks (~25 s to embed); measure before scaling | startup > 60s |
| LLM errors degrade answers | medium | grounded citations lost until model recovers | extractive fallback keeps the endpoint answering | trace mode=extractive_fallback |

## 9. Open questions

- [ ] Create a real (non-templated) question set; the current dev/held-out split is post-hoc
  (tuning already used the full set), so held-out numbers are a sanity check only.
- [ ] Calibrate judge against human labels: fill `human_score` in `docs/human_eval.csv` (30
  items generated by `scripts/make_human_eval.py`) and run `scripts/kappa.py`.
- [ ] Re-run `eval_grounded.py --limit 150 --judge` and `eval_rewrite.py` with an LLM on
  corpus v2; current reports are legacy corpus v1.
- [ ] Decide whether multi-query rewrite is worth a slow path on v2; the legacy v1 subset
  showed no recall gain at ~2.8 s/query.

## 10. Spec vs reality

| Spec said | Reality was | Change made | ADR |
|---|---|---|---|
| Qdrant dense + BM25 service | In-memory `HybridIndex` (BM25Okapi + numpy) rebuilt at startup; no Qdrant container | docker-compose runs only the API | 003 |
| 3 chunking strategies incl. semantic | Only `fixed` and `heading` implemented | semantic deferred; 3 configs measured | 001 |
| PDF text is clean Vietnamese | Helvetica in `insert_textbox` replaced `đ`, `ồ`, `ộ`, ... with `?`; golden amount regex found 0 facts | Rebuilt corpus with a Unicode TTF (Segoe UI / DejaVu, installed in Docker and CI), fixed the amount regex, rebuilt reports | 001, 002, 003 |
| Grid size {256,512,1024} x overlap {0,64,128} | Ran fixed-600/80, heading-600/80, heading-300/40; on golden v2 fixed-600/80 wins (1.000 named / 1.000 unnamed / MRR 0.8196 with routed + filter) | changed the default from heading-600/80 to fixed-600/80 | 001 |
| Grading by gold chunk id across chunkings | v1 gold ids came from heading chunking; v1 support used substring hint matching (`1` matched `10`) and ambiguous sampled values | Golden v2: unique product and one value per fact family per doc; `src/rag/golden.py` grades target document + family cue + whole-fact value; data tests lock stratification | 007 |
| Metadata filter on `doc_id`, `effective_date`, `doc_type` | Only routing existed on v1; added `doc_id` filter, then extended to exact product names on v2 (entities carried via manifest) | Current `routed` reaches 1.000 named / 1.000 unnamed, MRR 0.8196 vs `routed-no-filter` 0.600 / 0.900, MRR 0.685; `effective_date`/`doc_type` still unused | 006, 008 |
| Hybrid fusion RRF equal weights | Min-max weighted fusion measured better on unnamed questions: recall 0.900 / MRR 0.823 vs RRF60 0.883 / 0.755 | replaced equal RRF with BM25 0.6 / dense 0.4 min-max fusion | 008 |
| Embedding benchmark of 3 models | All three tie at 1.000 recall under the filter; MiniLM MRR 0.8196, 35.3 ms/q, 25.0 s build; potion 0.8036, 2.1 ms/q; mpnet 0.8112, 104.6 ms/q, 109.8 s build | kept MiniLM (best MRR); ADR 002 updated | 002 |
| Reranker adopted if it improves metrics | Measured on a 30-question subset (pool 10, heading config, with filter): named 1.000 / unnamed 1.000 / MRR 0.888; CPU cost ~0.4 s/pair (~4 s/query) | implemented, measured, kept off by default for latency | 003 |
| Golden set 150 questions, 5 types, 20% held-out | Golden v2 has 150 questions = 120 answerable (60 named-doc, 60 unnamed product-named; six fact families x 20) + 30 unanswerable; 5 original plan types not implemented (families used instead); post-hoc split 93/27 answerable and 27/3 unanswerable: recall 1.000 vs 1.000, citation precision 0.978 vs 0.963, refusal 1.000 vs 1.000 | split is post-hoc and a sanity check only; questions remain templated | 007 |
| Refusal from retrieval score threshold | Lexical overlap alone refused 8/30 out-of-scope on v2; added entity gate (known doc id or exact product name) + overlap 0.3 | sweep 0.1/0.2/0.3 all: share answered 1.000, citation 0.975, refusal 1.000 (n=30); base-product questions refused by design | 004 |
| Citation per claim | Extractive cites one chunk in the target document containing the cue and exact fact; grounded rejects answers with no in-context citation | citation precision reported for extractive (0.975) and legacy grounded (0.599 corpus v1) | 007 |
| Judge calibration with kappa >= 0.6 | No human calibration yet; 30 stratified samples & rule-based stand-in judge prepared in `docs/human_eval.csv`; legacy grounded judge was the same 7B model (self-graded 3.32/5, n=81) | fill `human_score` and run `scripts/kappa.py`; do not treat self-grade as independent | — |
| Grounded and rewrite evaluations after corpus v2 | `reports/m3-grounded.md` and `reports/rewrite.md` were measured on corpus v1 and need an LLM to re-run | marked legacy in reports and README; scripts updated to v2 support grading | — |
| LLM timeout falls back, no 500 | First implementation let the error propagate; now `search_policy` catches it and answers extractively | `mode="extractive_fallback"` in response and trace, covered by a test | — |
| Stream model tokens, first token <= 1.5s | `/chat/stream` validates the answer first (citation guard needs the full reply), then streams it as SSE chunks; first-token time equals full-answer time | documented; true token streaming is blocked by the citation guard design | — |
