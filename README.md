# Banking Policy RAG Assistant

[![ci](https://github.com/nhatlong220804/rag-banking-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/nhatlong220804/rag-banking-assistant/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.11%2B-3776AB)
![license](https://img.shields.io/badge/license-MIT-green)

Vietnamese banking-policy Q&A with **page-level citations**, **calibrated refusal**, guardrails,
tracing, and an evaluation suite that runs in CI.

> Status: working prototype on a synthetic corpus of 61 PDFs / 244 pages and a 150-question
> golden set v2. The default answerer is extractive and needs no API key. Every number below
> is measured; each links to the report that produced it.

**Reviewer fast path:**
[Case study](docs/case_study.md) ·
[Design doc](docs/design/001-ingestion-retrieval.md) ·
[ADRs](docs/adr) ·
[Reports index](reports/README.md) ·
[Architecture](docs/architecture.md) ·
[Runbook](docs/runbook.md) ·
[Human eval sample](docs/human_eval.csv)

## What this demonstrates

- **End-to-end RAG, not a notebook**: PDF parsing → chunking → routed hybrid retrieval with
  document/product metadata filtering → unit-aware extractive answers with citations →
  entity-gated refusal → FastAPI service.
- **Evaluation discipline**: a 150-question golden v2 set (six fact families, 30
  out-of-scope), dev/held-out split, retrieval and fusion ablations, a no-filter ablation, a
  3-model embedding benchmark, a CI regression gate that fails on a recall drop, and a 30-item
  human-eval CSV for judge calibration.
- **Production habits**: prompt-injection filter, PII redaction, rate limiting, request traces
  with cost, normalized-query cache, Docker, runbook, 8 ADRs, and a "Spec vs reality" section.
- **Measured trade-offs**: a cross-encoder reranker and multi-query/HyDE rewriting were
  implemented and were **not adopted** on the evidence; min-max weighted fusion and the
  product-name filter **were** adopted after measurement.
- **Debugging by measurement**: fixed corrupted Vietnamese diacritics in generated PDFs, a
  chunking-dependent grading bug, a load test that mis-counted 429s, a cleaner that removed
  repeated body paragraphs, and an ambiguous v1 golden set.

## Results at a glance

Measured on corpus v2 / golden v2 unless marked legacy.

| Area | Measured | Target | Report |
|---|---|---|---|
| Retrieval, named document (routed + doc/product filter) | recall@5 **1.000** | 0.85 | [m1-retrieval.md](reports/m1-retrieval.md) |
| Retrieval, unnamed product question | recall@5 **1.000** | 0.85 | [m1-retrieval.md](reports/m1-retrieval.md) |
| Retrieval, same router without metadata filter (ablation) | **0.600** named / **0.900** unnamed | — | [m1-retrieval.md](reports/m1-retrieval.md) |
| Retrieval ranking | MRR **0.8196** | 0.75 | [m1-retrieval.md](reports/m1-retrieval.md) |
| Held-out split (post-hoc, n=27) | recall@5 **1.000** (dev 1.000); MRR 0.850 vs 0.811 | 0.85 | [heldout_split.md](reports/heldout_split.md) |
| Citation precision, extractive | **0.975** | 0.90 | [m2-answer.md](reports/m2-answer.md) |
| Refusal on out-of-scope, extractive (n=30) | **1.000** (share answered 1.000) | 0.80 | [m2-answer.md](reports/m2-answer.md) |
| Grounded answers, local 7B model | 81/120 valid citations; precision 0.599; refusal 10/10; faithfulness 3.32/5 — **legacy corpus v1** | 0.90 / 0.80 / 0.85 | [m3-grounded.md](reports/m3-grounded.md) |
| `/chat` p95, 20 / 50 concurrent | **586.2 ms** / **411.4 ms** | ≤ 3000 ms | [load_test.md](reports/load_test.md) |
| CI regression gate, 30 questions | **1.0000** vs floor 0.95 | — | [ci_eval.md](reports/ci_eval.md) |

All headline retrieval/citation/refusal targets are met on golden v2, with two caveats stated
in every report: golden v2 is still templated, and every answerable question names a
document id or a unique product, so the metadata filter narrows retrieval to one document
(the `routed-no-filter` row is the harder signal). Grounded generation and query rewriting
were measured before the corpus rebuild; those reports are marked legacy until an LLM
re-runs them. Judge–human kappa is not measured yet: `docs/human_eval.csv` has 30 prepared
samples waiting for a human score.

## Architecture

```mermaid
flowchart LR
  PDFs[Policy PDFs] --> Ingest[Parse + clean]
  Ingest --> Chunk[Fixed-600/80 chunks + product metadata]
  Chunk --> BM25[(BM25)]
  Chunk --> Dense[(Dense vectors)]
  Q[Question] --> Guard[Guardrails]
  Guard --> Entity{Entity gate}
  Entity -->|no doc/product| Refuse[Refuse]
  Entity -->|doc id / exact product| Filter[Filter candidates to document]
  Entity -->|base product / other| Router{Route}
  Filter --> Router
  Router -->|doc id / quoted| BM25
  Router -->|paraphrase| Fusion[Weighted min-max fusion]
  BM25 --> Fusion
  Dense --> Fusion
  Fusion --> Answer{Unit-aware answer}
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
python scripts/build_eval.py       # 150-question golden v2 set
python scripts/build_sqlite.py     # fact table for the SQL tool
uvicorn src.api.main:app --port 8000
```

With the task runners: `make setup && make corpus && make serve` (Linux/macOS) or
`.\task.ps1 setup`, `.\task.ps1 corpus`, `.\task.ps1 serve` (Windows).

```bash
curl -s localhost:8000/chat \
  -H 'content-type: application/json' \
  -d '{"question":"Hạn mức tối đa của thẻ tín dụng cơ bản là bao nhiêu?"}'
```

Grounded mode: set `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` (any OpenAI-compatible endpoint;
the legacy evaluation used `qwen2.5:7b-instruct` via Ollama). Without them the service uses
the extractive answerer and still returns citations.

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
python scripts/build_corpus.py
python scripts/build_eval.py
python scripts/eval_retrieval.py        # chunking + retrieval + fusion/filter ablation
python scripts/eval_answer.py           # citation + refusal
python scripts/eval_heldout.py          # dev vs held-out
python scripts/eval_embeddings.py       # 3 multilingual embedding models
python scripts/eval_ci.py --limit 30 --min-recall 0.95   # CI gate
python scripts/load_test.py --concurrency 20,50 --requests 60  # needs a running server
python scripts/make_human_eval.py       # 30 samples -> docs/human_eval.csv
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
  [doc-id filter](docs/adr/006-doc-id-filter.md) ·
  [golden v2](docs/adr/007-golden-v2.md) ·
  [fusion + product filter](docs/adr/008-fusion-product-filter.md).
- [Eval rubric](docs/eval_rubric.md) · [Test plan](docs/test_plan.md) ·
  [Model card](docs/model_card.md) · [Runbook](docs/runbook.md) · [Bug log](docs/bug_log.md).
- [Case study](docs/case_study.md) — decisions, trade-offs, bugs found, and what is next.

## Repository map

```
src/rag/         ingest, chunk, retrieve, route, answer, generate, cache, trace, metrics, golden
src/agent/       tools (search_policy, count_facts) and tool router
src/guardrails/  injection filter, PII redaction, input length, rate limiter
src/api/         FastAPI /chat, /chat/stream, /health
eval/            golden set (150 questions: 120 answerable, 30 unanswerable)
tests/           119 unit / contract / data / resilience tests
docs/            design doc, ADRs, architecture, rubric, model card, runbook, case study, human eval CSV
reports/         measured ablations and eval results (index in reports/README.md)
scripts/         corpus/eval builders, eval runners, load test, human-eval sampler, trace summary
```

## Limitations and next steps

- Golden v2 is unambiguous but templated; unnamed questions name a unique product so the
  metadata filter makes retrieval near-exact. `routed-no-filter` (0.600 / 0.900) shows the
  harder case; a real user question set is still needed.
- The entity gate refuses questions that name only a base product ("thẻ tín dụng") because
  twelve variants share that base with different values; a disambiguation flow is future work.
- Grounded and rewrite reports are legacy corpus v1 measurements; they need an LLM re-run on
  corpus v2.
- Judge–human kappa is not measured yet: `docs/human_eval.csv` has 30 samples with a
  rule-based stand-in judge score; fill `human_score` and run `scripts/kappa.py`.
- Reranking is measured but off by default (~4 s/query on CPU); multi-query/HyDE was not
  adopted on the legacy subset.
- Cache and rate limiter are in-process; the demo has no authentication or document-level ACL.
- No streaming from the model itself: the answer is validated first, then streamed, because the
  citation guard needs the full reply.

## License

MIT — see [LICENSE](LICENSE). The corpus is synthetic; no customer data is used.
