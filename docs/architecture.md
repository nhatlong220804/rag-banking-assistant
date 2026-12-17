# Architecture

## Runtime request flow

```mermaid
sequenceDiagram
    participant U as Client
    participant A as FastAPI
    participant G as Guardrails
    participant R as Router
    participant I as Hybrid index
    participant Ans as Answerer
    participant T as Trace/cache

    U->>A: POST /chat {question}
    A->>G: rate limit, injection filter, PII redaction
    G-->>A: redacted question or guardrail refusal
    A->>R: choose tool
    R-->>A: search_policy or count_facts
    A->>I: routed search (BM25 ids, hybrid otherwise)
    I-->>A: top-k hits with scores
    A->>Ans: extractive or grounded answer
    Ans-->>A: answer + citations + refusal
    A->>T: trace_id, scores, latency, tokens/cost
    A-->>U: answer, citations, tool, refused, mode, trace_id
```

## Components

| Component | Responsibility | Where |
|---|---|---|
| Ingestion | PDF → pages, manifest product metadata, header/footer removal (first 2 / last 1 lines) | `src/rag/ingest.py` |
| Chunking | fixed-600/80 (selected, 427 chunks) and heading-aware (measured) | `src/rag/chunk.py` |
| Index | BM25 + dense vectors, min-max weighted fusion (BM25 0.6 / dense 0.4); `doc_id` filter | `src/rag/retrieve.py` |
| Routing | ids/quoted phrases → BM25, else hybrid; `POL-xxx` id or exact product name filters candidates | `src/rag/router.py` |
| Extractive answerer | entity gate + unit-aware best sentence; cannot hallucinate; overlap refusal | `src/rag/answer.py` |
| Grounded answerer | entity gate + LLM + context budget + citation guard | `src/rag/generate.py` |
| Tools | `search_policy`, parameterised `count_facts` (no free-form SQL) | `src/agent/tools.py` |
| Guardrails | injection regex, PII masks, input length, rate limiter | `src/guardrails/` |
| Cache/trace | normalized-query cache, JSONL trace with scores/cost | `src/rag/cache.py`, `src/rag/trace.py` |
| API | `/chat`, `/chat/stream`, `/health` | `src/api/main.py` |
| Evaluation | retrieval, answer, grounded, embeddings, rewrite, load, CI gate | `scripts/`, `eval/` |

## Data

- Corpus v2 built at image-build time by `scripts/build_corpus.py`: 61 synthetic PDFs / 244
  pages, 60 unique products (5 bases x 12 tiers), one fee/limit/income/duration per doc, Unicode TTF.
- Manifest: `data/corpus/manifest.json` with `doc_id`, title, product, version, pages, path;
  `product` is attached to pages/chunks for the metadata filter.
- Golden set v2: `eval/golden.jsonl` (150 questions = 120 answerable across six families +
  30 unanswerable); each answerable item has `question`, `gold`, `type`, `family`, `subset`,
  `doc_id`, `product`, `answer_hint`, `section`, `split` (ADR 007).
- Citation id: `{doc_id}:p{page}:c{index}`; supporting chunks are checked by target document,
  family cue and whole-fact value (`src/rag/golden.py`).

## Deployment

`Dockerfile` installs fonts, installs the package, and builds the corpus and SQLite fact table
inside the image. `docker-compose.yml` exposes the API on port 8000 with a healthcheck.
Sensitive configuration comes from the environment; see `.env.example`. The service is a
demo: there is no authentication or document-level ACL yet.

## Failure behaviour

The full table is in [design doc §5.4](design/001-ingestion-retrieval.md#54-failure-modes).
Highlights:

- Missing corpus → `/health` degraded, `/chat` 503 `corpus_not_loaded`.
- No known document id or exact product in the question → entity gate refusal, no LLM call.
- LLM timeout/error → extractive fallback (`mode="extractive_fallback"`), never a 500.
- Missing fact DB → 503 `fact_database_missing`.
- Over-limit input → 422; rate limit → 429; injection → `tool="guardrail"`.
- Grounded answer without an in-context citation → refusal, not shipped.
