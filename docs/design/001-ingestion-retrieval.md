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
| Time box | solo project, milestone branches m1–m9 | PLAN.md |
| Budget | $0 API required for default path; optional OpenAI-compatible LLM | PLAN.md §2 |
| Latency target | p95 <= 3s non-streaming, <= 1.5s first token streaming | PLAN.md §1 |
| Data volume | 61 PDFs, 247 pages (60 templated + 1 adversarial) | reports/m1-retrieval.md |
| Golden set | 130 questions: 120 answerable (53 named-doc, 67 unnamed), 10 unanswerable | eval/golden.jsonl |
| Team size | 1 | PLAN.md §2 |

## 4. Options considered

| Option | How it works | Why rejected / chosen | Evidence |
|---|---|---|---|
| Fixed 600/80 chunks | Cut every 600 chars, 80 overlap | Worse named-doc recall with routing: 0.472 vs 0.566 | reports/m1-retrieval.md |
| Heading-aware 600/80 | Split on headings, then fixed windows | **Chosen**: best routed recall and keeps section labels | reports/m1-retrieval.md |
| Heading-aware 300/40 | Smaller sections, more chunks (522) | Named-doc recall collapses to 0.057 | reports/m1-retrieval.md |
| Dense only | Multilingual MiniLM embeddings | 0.896 unnamed recall but 0.000 named-doc (no id matching) | reports/m1-retrieval.md |
| BM25 only | Lexical retrieval | 0.566 named-doc but 0.731 unnamed | reports/m1-retrieval.md |
| Hybrid RRF | Equal-weight RRF k=60 over both | Best unnamed recall 0.910, weak on ids (0.208) | reports/m1-retrieval.md |
| Routed | Identifiers/quoted phrases to BM25, else hybrid | **Chosen default**: 0.566 named, 0.910 unnamed, MRR 0.426 | reports/m1-retrieval.md |
| Hybrid + cross-encoder rerank | Rerank top 20 then keep 5 | Named half 0.604 but unnamed drops to 0.821; measured, not adopted | reports/m1-retrieval.md, ADR 003 |
| Qdrant dense index | External vector DB | Not needed for 330 chunks; replaced by in-memory index | see §10 |
| Multi-query rewrite | 3 LLM variants + RRF | +0.10 recall, +0.17 MRR on 20 questions, ~3.1 s/query | measured, not default | reports/rewrite.md, ADR 005 |
| HyDE | LLM hypothetical answer + RRF | recall -0.05, MRR +0.16, ~3.0 s/query | measured, not adopted | reports/rewrite.md, ADR 005 |

## 5. Design

### 5.1 Components

- `src/rag/ingest.py`: `read_corpus` parses PDFs with pymupdf and drops repeated header/footer
  lines (`clean_pages`).
- `src/rag/chunk.py`: heading-aware chunking into `Chunk` records with page and section.
- `src/rag/retrieve.py`: `HybridIndex` holds BM25 (`rank_bm25`) and dense vectors (numpy) and
  returns `Hit(chunk, score)` for `bm25`, `dense`, or `hybrid` (RRF).
- `src/rag/router.py`: `route(query)` returns `bm25` for document ids / quoted phrases, else
  `hybrid`.
- `src/rag/answer.py`: `ExtractiveAnswerer` quotes the sentence with the requested number;
  refusal by lexical overlap.
- `src/rag/generate.py`: `GroundedAnswerer` prompts an OpenAI-compatible LLM with the top
  chunks as data and accepts only answers whose citations exist in the retrieved context.
- `src/agent/tools.py`: `search_policy` (answerer + cache) and `count_facts` (one parameterised
  SQLite query, no free-form SQL).
- `src/guardrails/`: injection filter, PII redaction, input length, in-memory rate limiter.
- `src/rag/cache.py`, `src/rag/trace.py`: normalized-query cache and JSONL request traces.
- `src/api/main.py`: FastAPI `/chat` and `/health`.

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
  `section: str`, `text: str`.
- Citation string: the `chunk_id` of a chunk present in the response context. A citation that
  is not in the retrieved set is rejected.
- `eval/golden.jsonl` item: `question: str`, `gold: list[str]` (empty for unanswerable),
  `type: str`, `subset: "named-doc" | "unnamed" | "unanswerable"`, `doc_id: str`,
  `answer_hint: str`.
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
| Recall@5, named doc | any gold chunk in top 5 | 53 golden questions | >= 0.85 | reports/m1-retrieval.md |
| Recall@5, unnamed | any gold chunk in top 5 | 67 golden questions | >= 0.85 | reports/m1-retrieval.md |
| Citation precision, extractive | cited chunk contains answer hint | 120 answerable | >= 0.90 | reports/m2-answer.md |
| Citation precision, grounded | cited chunk contains answer hint | 120 answerable | >= 0.90 | reports/m3-grounded.md |
| Refusal accuracy | unanswerable questions refused | 10 unanswerable | >= 0.80 | reports/m2-answer.md |
| Judge faithfulness | rubric 1–5, normalized | grounded answers | >= 0.85 | reports/m3-grounded.md |
| Judge–human kappa | Cohen's kappa | 30 pairs | >= 0.60 | not measured |
| p95 /chat latency | load test | 20 and 50 concurrent, 60 requests | <= 3000 ms | reports/load_test.md |
| Recall@5 held-out | routed, top 5 | 24 held-out answerable questions | >= 0.85 | reports/heldout_split.md |

Measured: named recall 0.566 (routed, heading-600/80), unnamed 0.910, citation precision 0.525
extractive / 0.692 grounded, refusal 0.70 extractive / 1.00 grounded, self-graded
faithfulness 2.93/5, p95 465 ms at 20 concurrent / 712 ms at 50 concurrent (0 errors, with the
rate limiter raised for the test; default guardrail is 30 req/60s). The named-half and
citation-precision targets are missed (§10).

## 8. Risks

| Risk | Likelihood | Impact | Mitigation | Early signal |
|---|---|---|---|---|
| Golden set is templated and easier than real questions | high | metrics overstate accuracy | split named/unnamed, state the limit in every report | unnamed recall diverges on real questions |
| Refusal threshold tuned on the same 10 questions | high | optimistic refusal accuracy | sweep reported in full | new unanswerable set shows lower refusal |
| Citation precision capped by top-1 citation | high | compliance answer cites a supporting-but-not-best chunk | grounded mode cites model-chosen chunk; top-k citation candidate still open | precision stays ~0.5 after rerank |
| Judge is the same model that answered | high | self-grade is not independent | keep kappa unmeasured until a second judge/human labels | kappa < 0.6 |
| In-memory index rebuilds at every start | medium | slow cold start for larger corpus | fine at 330 chunks; measure before scaling | startup > 10s |
| LLM errors degrade answers | medium | grounded citations lost until model recovers | extractive fallback keeps the endpoint answering | trace mode=extractive_fallback |

## 9. Open questions

- [ ] Create a real (non-templated) question set; the current dev/held-out split is post-hoc
  (tuning already used the full set), so held-out numbers are a sanity check only.
- [ ] Calibrate judge against human labels (30 pairs) and compute Cohen's kappa.
- [ ] Decide whether multi-query is worth a slow path (or async offline pass); it lifts
  recall 0.65 -> 0.75 on the 20-question subset but costs ~3.1 s and one LLM call per query.

## 10. Spec vs reality

| Spec said | Reality was | Change made | ADR |
|---|---|---|---|
| Qdrant dense + BM25 service | In-memory `HybridIndex` (BM25Okapi + numpy) rebuilt at startup; no Qdrant container | docker-compose runs only the API | 003 |
| 3 chunking strategies incl. semantic | Only `fixed` and `heading` implemented | semantic deferred; 3 configs measured | 001 |
| Grid size {256,512,1024} x overlap {0,64,128} | Ran fixed-600/80, heading-600/80, heading-300/40 | chose heading-600/80 with evidence | 001 |
| Embedding benchmark of 3 models | Ran MiniLM-L12-v2 (unnamed 0.910, MRR 0.426, 40 ms/q), potion-multilingual-128M (0.746, 1.4 ms/q) and mpnet-base-v2 (0.881, 100 ms/q, 230 s build) | kept MiniLM; ADR 002 updated with the 3-model table | 002 |
| Reranker adopted if it improves metrics | Rerank lifts named recall to 0.604 but drops unnamed to 0.821 | implemented, measured, kept off by default | 003 |
| Golden set 150 questions, 5 types, 20% held-out | 130 questions (120 answerable: 53 named / 67 unnamed; 10 unanswerable); types recorded as `days` and `unanswerable` because the amount regex expects dots while PDFs use commas; a deterministic 80/20 split was added later (96 dev / 24 held-out answerable): retrieval recall@5 0.740 dev vs 0.833 held-out, extractive citation precision 0.510 vs 0.583, refusal 0.625 (n=8) vs 1.000 (n=2) | split is post-hoc and reported as a sanity check; grounded eval remains overall only | — |
| Refusal from retrieval score threshold | Lexical overlap threshold 0.2; RRF scores are not comparable across modes | refusal policy written around overlap + citation guard | 004 |
| Citation per claim | Extractive cites the top chunk; grounded rejects answers with no in-context citation | citation precision reported for both modes | 004 |
| Judge calibration with kappa >= 0.6 | No human calibration; judge was the same local 7B model (self-graded 2.93/5) | reported as a self-grade, not an independent measure | — |
| LLM timeout falls back, no 500 | First implementation let the error propagate; now `search_policy` catches it and answers extractively | `mode="extractive_fallback"` in response and trace, covered by a test | — |
| Stream model tokens, first token <= 1.5s | `/chat/stream` validates the answer first (citation guard needs the full reply), then streams it as SSE chunks; first-token time equals full-answer time | documented; true token streaming is blocked by the citation guard design | — |
