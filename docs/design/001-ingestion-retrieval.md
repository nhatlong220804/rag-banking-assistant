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
| Time box | solo project, milestone branches m1–m18 | PLAN.md |
| Budget | $0 API required for default path; optional OpenAI-compatible LLM | PLAN.md §2 |
| Latency target | p95 <= 3s non-streaming, <= 1.5s first token streaming | PLAN.md §1 |
| Data volume | 61 PDFs, 247 pages (60 templated + 1 adversarial), Unicode TTF text | reports/m1-retrieval.md |
| Golden set | 130 questions: 120 answerable (58 named-doc, 62 unnamed; 48 amount, 72 days), 10 unanswerable | eval/golden.jsonl |
| Team size | 1 | PLAN.md §2 |

## 4. Options considered

| Option | How it works | Why rejected / chosen | Evidence |
|---|---|---|---|
| Fixed 600/80 chunks | Cut every 600 chars, 80 overlap | **Chosen**: best routed recall (0.983/0.806) and MRR (0.701) with the doc-id filter, 302 chunks | reports/m1-retrieval.md |
| Heading-aware 600/80 | Split on headings, then fixed windows | Routed: named 0.966, unnamed 0.806, MRR 0.640 after clean-text rebuild | reports/m1-retrieval.md |
| Heading-aware 300/40 | Smaller sections, more chunks (509) | Routed named-doc recall 0.845, unnamed 0.710 | reports/m1-retrieval.md |
| Dense only | Multilingual MiniLM embeddings | 0.790 unnamed recall but 0.121 named-doc (weak id matching) | reports/m1-retrieval.md |
| BM25 only | Lexical retrieval | 0.810 named-doc (no metadata filter) but 0.710 unnamed | reports/m1-retrieval.md |
| Hybrid RRF | Equal-weight RRF k=60 over both | Best unnamed recall 0.806, weak on ids (0.448) | reports/m1-retrieval.md |
| Routed + doc-id filter | Identifiers/quoted phrases to BM25 filtered to named doc, else hybrid | **Chosen default**: 0.983 named, 0.806 unnamed, MRR 0.701 | reports/m1-retrieval.md, ADR 006 |
| Hybrid + cross-encoder rerank | Rerank pool 10 then keep 5 (30-question subset) | Subset named 1.000 / unnamed 0.850, MRR 0.694; ~0.4 s/pair on CPU | reports/m1-retrieval.md, ADR 003 |
| Qdrant dense index | External vector DB | Not needed for 302 chunks; replaced by in-memory index | see §10 |
| Multi-query rewrite | 3 LLM variants + RRF | recall flat 0.95, MRR 0.756->0.752 on 20 questions, ~2.8 s/query | measured, not default | reports/rewrite.md, ADR 005 |
| HyDE | LLM hypothetical answer + RRF | recall flat 0.95, MRR 0.756->0.681, ~2.7 s/query | measured, not adopted | reports/rewrite.md, ADR 005 |

## 5. Design

### 5.1 Components

- `src/rag/ingest.py`: `read_corpus` parses PDFs with pymupdf and drops repeated header/footer
  lines (`clean_pages`).
- `src/rag/chunk.py`: fixed and heading-aware chunking into `Chunk` records; fixed 600/80 is
  the selected default, heading keeps section labels for comparison.
- `src/rag/retrieve.py`: `HybridIndex` holds BM25 (`rank_bm25`) and dense vectors (numpy) and
  returns `Hit(chunk, score)` for `bm25`, `dense`, or `hybrid` (RRF); `search(..., doc_id=...)`
  restricts candidates to one document before ranking.
- `src/rag/router.py`: `route(query)` returns `bm25` for document ids / quoted phrases, else
  `hybrid`; `doc_id(query)` extracts the named document identifier for the metadata filter.
- `src/rag/answer.py`: `ExtractiveAnswerer` quotes the sentence with the requested number;
  refusal by lexical overlap.
- `src/rag/generate.py`: `GroundedAnswerer` prompts an OpenAI-compatible LLM with the top
  chunks as data and accepts only answers whose citations exist in the retrieved context.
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
  `section: str`, `text: str`.
- Citation string: the `chunk_id` of a chunk present in the response context. A citation that
  is not in the retrieved set is rejected.
- `eval/golden.jsonl` item: `question: str`, `gold: list[str]` (empty for unanswerable),
  `type: "amount" | "days" | "unanswerable"`, `subset: "named-doc" | "unnamed" | "unanswerable"`,
  `doc_id: str`, `answer_hint: str`, `split: "dev" | "held-out"`.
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
| Recall@5, named doc | any gold chunk in top 5 | 58 golden questions | >= 0.85 | reports/m1-retrieval.md |
| Recall@5, unnamed | any gold chunk in top 5 | 62 golden questions | >= 0.85 | reports/m1-retrieval.md |
| Citation precision, extractive | cited chunk contains answer hint | 120 answerable | >= 0.90 | reports/m2-answer.md |
| Citation precision, grounded | cited chunk contains answer hint | 120 answerable | >= 0.90 | reports/m3-grounded.md |
| Refusal accuracy | unanswerable questions refused | 10 unanswerable | >= 0.80 | reports/m2-answer.md |
| Judge faithfulness | rubric 1–5, normalized | grounded answers | >= 0.85 | reports/m3-grounded.md |
| Judge–human kappa | Cohen's kappa | 30 pairs | >= 0.60 | not measured |
| p95 /chat latency | load test | 20 and 50 concurrent, 60 requests | <= 3000 ms | reports/load_test.md |
| Recall@5 held-out | routed, top 5 | 24 held-out answerable questions | >= 0.85 | reports/heldout_split.md |

Measured: named recall 0.983 (routed + doc-id filter, fixed-600/80), unnamed 0.806, MRR
0.701, citation precision 0.592 extractive / 0.599 grounded, refusal 0.60 extractive / 1.00
grounded, self-graded faithfulness 3.32/5, p95 73.9 ms at 20 concurrent / 106.1 ms at 50
concurrent (0 errors, with the rate limiter raised for the test; default guardrail is
30 req/60s). Held-out retrieval recall@5 is 0.958 (n=24) vs 0.875 dev (n=96). The unnamed
half (0.806 < 0.85), MRR (0.701 < 0.75), citation-precision and extractive-refusal targets
are missed (§10); named recall clears its target after the doc-id filter (ADR 006).

## 8. Risks

| Risk | Likelihood | Impact | Mitigation | Early signal |
|---|---|---|---|---|
| Golden set is templated and easier than real questions | high | metrics overstate accuracy | split named/unnamed, state the limit in every report | unnamed recall diverges on real questions |
| Refusal threshold tuned on the same 10 questions | high | optimistic refusal accuracy | sweep reported in full | new unanswerable set shows lower refusal |
| Citation precision capped by top-1 citation and ambiguous templated questions | high | compliance answer cites a supporting-but-not-best chunk | grounded mode cites model-chosen chunk; top-k citation and disambiguated questions still open | precision stays ~0.5 after rerank |
| Judge is the same model that answered | high | self-grade is not independent | keep kappa unmeasured until a second judge/human labels | kappa < 0.6 |
| In-memory index rebuilds at every start | medium | slow cold start for larger corpus | fine at 302 chunks (~6 s to embed); measure before scaling | startup > 60s |
| LLM errors degrade answers | medium | grounded citations lost until model recovers | extractive fallback keeps the endpoint answering | trace mode=extractive_fallback |

## 9. Open questions

- [ ] Create a real (non-templated) question set; the current dev/held-out split is post-hoc
  (tuning already used the full set), so held-out numbers are a sanity check only.
- [ ] Calibrate judge against human labels (30 pairs) and compute Cohen's kappa.
- [ ] Decide whether multi-query is worth a slow path (or async offline pass); on the
  20-question subset baseline recall is already 0.95, so it adds ~2.8 s and one LLM call per
  query with no recall gain.

## 10. Spec vs reality

| Spec said | Reality was | Change made | ADR |
|---|---|---|---|
| Qdrant dense + BM25 service | In-memory `HybridIndex` (BM25Okapi + numpy) rebuilt at startup; no Qdrant container | docker-compose runs only the API | 003 |
| 3 chunking strategies incl. semantic | Only `fixed` and `heading` implemented | semantic deferred; 3 configs measured | 001 |
| PDF text is clean Vietnamese | Helvetica in `insert_textbox` replaced `đ`, `ồ`, `ộ`, ... with `?`; golden amount regex found 0 facts | Rebuilt corpus with a Unicode TTF (Segoe UI / DejaVu, installed in Docker and CI), fixed the amount regex, rebuilt golden (48 amount / 72 days) and all reports | 001, 002, 003 |
| Grid size {256,512,1024} x overlap {0,64,128} | Ran fixed-600/80, heading-600/80, heading-300/40; after the Unicode rebuild and doc-id filter fixed-600/80 wins (0.983 named / 0.806 unnamed / MRR 0.701) | switched the default from heading-600/80 to fixed-600/80 | 001 |
| Grading by gold chunk id across chunkings | Gold ids came from heading chunking; comparing them to fixed chunks matched different spans | Added `src/rag/golden.py` `support_ids` (answer_hint + doc match) and re-measured every retrieval eval | — |
| Metadata filter on `doc_id`, `effective_date`, `doc_type` | Only routing existed; BM25 still ranked all 302 chunks, so named-doc recall was 0.810 and MRR 0.628 | Added `router.doc_id` + `HybridIndex.search(doc_id=...)`; named recall 0.983, MRR 0.701, citation precision 0.525 → 0.592; effective_date/doc_type remain unused | 006 |
| Embedding benchmark of 3 models | Ran MiniLM-L12-v2 (unnamed 0.806, MRR 0.701, 29.9 ms/q, 19.5 s build), potion-multilingual-128M (0.774, 1.4 ms/q) and mpnet-base-v2 (0.742, 82.9 ms/q, 84.6 s build) | kept MiniLM; ADR 002 updated with the 3-model table | 002 |
| Reranker adopted if it improves metrics | Measured on a 30-question subset (pool 10, heading config, with doc filter): named 1.000 / unnamed 0.850 / MRR 0.694; CPU cost ~0.4 s/pair (~4 s/query) | implemented, measured, kept off by default for latency | 003 |
| Golden set 150 questions, 5 types, 20% held-out | 130 questions (120 answerable: 58 named / 62 unnamed; 48 amount / 72 days; 10 unanswerable); deterministic 80/20 split added post-hoc (96 dev / 24 held-out answerable): retrieval recall@5 0.875 dev vs 0.958 held-out, extractive citation precision 0.604 vs 0.542, refusal 0.625 (n=8) vs 0.500 (n=2) | split is post-hoc and reported as a sanity check; grounded eval remains overall only | — |
| Refusal from retrieval score threshold | Lexical overlap threshold; sweep 0.1/0.2/0.3 refuses 0.00/0.20/0.60 of unanswerable with citation 0.592 | chose overlap 0.3; refusal policy written around overlap + citation guard | 004 |
| Citation per claim | Extractive cites the top chunk; grounded rejects answers with no in-context citation | citation precision reported for both modes | 004 |
| Judge calibration with kappa >= 0.6 | No human calibration; judge was the same local 7B model (self-graded 3.32/5, n=81) | reported as a self-grade, not an independent measure | — |
| LLM timeout falls back, no 500 | First implementation let the error propagate; now `search_policy` catches it and answers extractively | `mode="extractive_fallback"` in response and trace, covered by a test | — |
| Stream model tokens, first token <= 1.5s | `/chat/stream` validates the answer first (citation guard needs the full reply), then streams it as SSE chunks; first-token time equals full-answer time | documented; true token streaming is blocked by the citation guard design | — |
