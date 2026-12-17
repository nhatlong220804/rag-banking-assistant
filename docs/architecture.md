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
| Ingestion | PDF → pages, repeated header/footer removal | `src/rag/ingest.py` |
| Chunking | fixed-600/80 (selected) and heading-aware (measured) | `src/rag/chunk.py` |
| Index | BM25, dense vectors, RRF fusion | `src/rag/retrieve.py` |
| Routing | ids/quoted phrases → BM25, else hybrid; named doc id also filters candidates | `src/rag/router.py` |
| Extractive answerer | quotes a sentence; cannot hallucinate; overlap refusal | `src/rag/answer.py` |
| Grounded answerer | LLM + context budget + citation guard | `src/rag/generate.py` |
| Tools | `search_policy`, parameterised `count_facts` (no free-form SQL) | `src/agent/tools.py` |
| Guardrails | injection regex, PII masks, input length, rate limiter | `src/guardrails/` |
| Cache/trace | normalized-query cache, JSONL trace with scores/cost | `src/rag/cache.py`, `src/rag/trace.py` |
| API | `/chat`, `/chat/stream`, `/health` | `src/api/main.py` |
| Evaluation | retrieval, answer, grounded, embeddings, rewrite, load, CI gate | `scripts/`, `eval/` |

## Data

- Corpus built at image-build time by `scripts/build_corpus.py` (synthetic, Unicode TTF font).
- Manifest: `data/corpus/manifest.json` with `doc_id`, title, product, version, pages, path.
- Golden set: `eval/golden.jsonl`; each item has `question`, `gold`, `type`, `subset`,
  `doc_id`, `answer_hint`, `split`.
- Citation id: `{doc_id}:p{page}:c{index}`.

## Deployment

`Dockerfile` installs fonts, installs the package, and builds the corpus and SQLite fact table
inside the image. `docker-compose.yml` exposes the API on port 8000 with a healthcheck.
Sensitive configuration comes from the environment; see `.env.example`. The service is a
demo: there is no authentication or document-level ACL yet.

## Failure behaviour

The full table is in [design doc §5.4](design/001-ingestion-retrieval.md#54-failure-modes).
Highlights:

- Missing corpus → `/health` degraded, `/chat` 503 `corpus_not_loaded`.
- LLM timeout/error → extractive fallback (`mode="extractive_fallback"`), never a 500.
- Missing fact DB → 503 `fact_database_missing`.
- Over-limit input → 422; rate limit → 429; injection → `tool="guardrail"`.
- Grounded answer without an in-context citation → refusal, not shipped.
