# Banking Policy RAG Assistant

[![ci](https://github.com/nhatlong220804/rag-banking-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/nhatlong220804/rag-banking-assistant/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.11%2B-3776AB)
![license](https://img.shields.io/badge/license-MIT-green)

Vietnamese banking-policy Q&A with **page-level citations**, **calibrated refusal**, guardrails,
tracing, and an evaluation suite that runs in CI.

> Status: working prototype on a synthetic corpus of 61 PDFs / 247 pages. The default answerer
> is extractive and needs no API key. Every number below is measured; each links to the report
> that produced it.

**Reviewer fast path:**
[Case study](docs/case_study.md) ·
[Design doc](docs/design/001-ingestion-retrieval.md) ·
[ADRs](docs/adr) ·
[Reports index](reports/README.md) ·
[Architecture](docs/architecture.md) ·
[Runbook](docs/runbook.md)

## What this demonstrates

- **End-to-end RAG, not a notebook**: PDF parsing → chunking → hybrid retrieval → answer with
  citations → refusal → FastAPI service.
- **Evaluation discipline**: a 130-question golden set, dev/held-out split, retrieval
  ablation, 3-model embedding benchmark, grounded generation with a local LLM, and a CI
  regression gate that fails on a recall drop.
- **Production habits**: prompt-injection filter, PII redaction, rate limiting, request traces
  with cost, normalized-query cache, Docker, runbook, ADRs, and a "Spec vs reality" section.
- **Measured trade-offs**: a cross-encoder reranker and multi-query/HyDE rewriting are
  implemented and were **not adopted** because the latency/recall evidence did not justify them.
- **Debugging by measurement**: found and fixed corrupted Vietnamese text in the generated
  PDFs and a chunking-dependent grading bug, then re-ran every number and updated every doc.

## Results at a glance

| Area | Measured | Target | Report |
|---|---|---|---|
| Retrieval, named document (routed, doc-id filter, fixed-600/80) | recall@5 **0.983** | 0.85 | [m1-retrieval.md](reports/m1-retrieval.md) |
| Retrieval, no document id in question | recall@5 **0.806** | 0.85 | [m1-retrieval.md](reports/m1-retrieval.md) |
| Retrieval ranking | MRR **0.701** | 0.75 | [m1-retrieval.md](reports/m1-retrieval.md) |
| Held-out split (post-hoc, n=24) | recall@5 **0.958** (dev 0.875) | 0.85 | [heldout_split.md](reports/heldout_split.md) |
| Citation precision, extractive | **0.592** | 0.90 | [m2-answer.md](reports/m2-answer.md) |
| Refusal on out-of-scope, extractive | **0.600** | 0.80 | [m2-answer.md](reports/m2-answer.md) |
| Grounded answers with a valid citation | **81 / 120** | — | [m3-grounded.md](reports/m3-grounded.md) |
| Grounded citation precision / refusal | **0.599** / **10/10** | 0.90 / 0.80 | [m3-grounded.md](reports/m3-grounded.md) |
| Faithfulness judge (self-graded, n=81) | **3.32 / 5** | 0.85 norm | [m3-grounded.md](reports/m3-grounded.md) |
| `/chat` p95, 20 / 50 concurrent | **73.9 ms** / **106.1 ms** | ≤ 3000 ms | [load_test.md](reports/load_test.md) |
| CI regression gate, 30 questions | **0.8333** vs floor 0.80 | — | [ci_eval.md](reports/ci_eval.md) |

The retrieval, citation and refusal targets are **not met**. The reasons and the failed
alternatives are documented rather than hidden: see the [case study](docs/case_study.md) and
the design doc's [Spec vs reality](docs/design/001-ingestion-retrieval.md#10-spec-vs-reality).

## Architecture

```mermaid
flowchart LR
  PDFs[Policy PDFs] --> Ingest[Parse + clean]
  Ingest --> Chunk[Fixed-600/80 chunks]
  Chunk --> BM25[(BM25)]
  Chunk --> Dense[(Dense vectors)]
  Q[Question] --> Guard[Guardrails]
  Guard --> Router{Route}
  Router -->|doc id / quoted| BM25
  Router -->|paraphrase| Fusion[Hybrid RRF]
  BM25 -->|filter to named doc_id| Fusion
  Dense --> Fusion
  BM25 --> Answer{Answer}
  Fusion --> Answer
  Answer -->|no key| Extractive[Extractive + citation]
  Answer -->|LLM configured| Grounded[Grounded + citation guard]
  Extractive --> API[FastAPI /chat, /chat/stream]
  Grounded --> API
  API --> Obs[(Cache + JSONL trace)]
```

More detail: [docs/architecture.md](docs/architecture.md) and the
[design doc](docs/design/001-ingestion-retrieval.md).

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

python scripts/build_corpus.py     # synthetic policy PDFs + manifest
python scripts/build_sqlite.py     # fact table for the SQL tool
uvicorn src.api.main:app --port 8000
```

With the task runners: `make setup && make corpus && make serve` (Linux/macOS) or
`.\task.ps1 setup`, `.\task.ps1 corpus`, `.\task.ps1 serve` (Windows).

```bash
curl -s localhost:8000/chat \
  -H 'content-type: application/json' \
  -d '{"question":"phí thường niên của thẻ tín dụng là bao nhiêu?"}'
```

Grounded mode: set `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` (any OpenAI-compatible endpoint;
the evaluation used `qwen2.5:7b-instruct` via Ollama). Without them the service uses the
extractive answerer and still returns citations.

## API

| Endpoint | Purpose |
|---|---|
| `POST /chat` | Answer with citations, refusal flag, mode, and `trace_id` |
| `POST /chat/stream` | Same validated answer as SSE (`meta`, `token`, `done`) |
| `GET /health` | Corpus size, LLM configuration, cache stats, rate-limit settings |

Request/response schemas and failure modes are in
[design doc §5](docs/design/001-ingestion-retrieval.md#5-design).

## Evaluation

Run the same measurements locally:

```bash
python scripts/eval_retrieval.py        # chunking + retrieval ablation
python scripts/eval_answer.py           # citation + refusal
python scripts/eval_heldout.py          # dev vs held-out
python scripts/eval_embeddings.py       # 3 multilingual embedding models
python scripts/eval_ci.py --limit 30 --min-recall 0.80   # CI gate
python scripts/load_test.py --concurrency 20,50 --requests 60  # needs a running server
```

`eval_grounded.py` and `eval_rewrite.py` need an OpenAI-compatible model. Each script writes
the report it owns; [reports/README.md](reports/README.md) is the index.

## Design docs

This repo is written spec-first; the implementation was measured against the spec and the
differences are recorded.

- [Design doc 001](docs/design/001-ingestion-retrieval.md) — chunk/metadata/citation contracts,
  interfaces, failure modes, rollout, spec vs reality.
- ADRs: [chunking](docs/adr/001-chunking.md) ·
  [embedding model](docs/adr/002-embedding-model.md) ·
  [hybrid + rerank](docs/adr/003-hybrid-rerank.md) ·
  [refusal policy](docs/adr/004-refusal-policy.md) ·
  [query rewriting](docs/adr/005-query-rewrite.md) ·
  [doc-id filter](docs/adr/006-doc-id-filter.md).
- [Eval rubric](docs/eval_rubric.md) · [Test plan](docs/test_plan.md) ·
  [Model card](docs/model_card.md) · [Runbook](docs/runbook.md) · [Bug log](docs/bug_log.md).
- [Case study](docs/case_study.md) — decisions, trade-offs, bugs found, and what is next.

## Repository map

```
src/rag/         ingest, chunk, retrieve, route, answer, generate, cache, trace, metrics
src/agent/       tools (search_policy, count_facts) and tool router
src/guardrails/  injection filter, PII redaction, input length, rate limiter
src/api/         FastAPI /chat, /chat/stream, /health
eval/            golden set (130 questions, 48 amount / 72 day / 10 unanswerable)
tests/           100 unit / contract / resilience tests
docs/            design doc, ADRs, architecture, rubric, model card, runbook, case study
reports/         measured ablations and eval results (index in reports/README.md)
scripts/         corpus builder, eval runners, load test, trace summary
```

## Limitations and next steps

- The golden set is templated from corpus facts and easier than real user questions; the
  dev/held-out split was added post-hoc, so held-out is a sanity check, not an untouched holdout.
- The citation guard checks that a cited chunk contains the answer value, not that the sentence
  answers the question; top-1 citation caps precision. The templated question set is also
  ambiguous within a document (several values share a section), so citation precision stays
  below target. Grounded and rewrite reports were measured before the doc-id filter (ADR 006).
- The faithfulness judge was the same 7B model that wrote the answers: 3.32/5 is a self-grade.
  Judge–human kappa is not measured yet; `scripts/kappa.py` and a CSV template are ready.
- Reranking is measured but off by default (~4 s/query on CPU); multi-query/HyDE showed no
  recall gain on the measured subset.
- Cache and rate limiter are in-process; the demo has no authentication or document-level ACL.
- No streaming from the model itself: the answer is validated first, then streamed, because the
  citation guard needs the full reply.

## License

MIT — see [LICENSE](LICENSE). The corpus is synthetic; no customer data is used.
