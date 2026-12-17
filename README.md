# Production RAG + Agent — Banking Policy Assistant

[![ci](https://github.com/nhatlong220804/rag-banking-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/nhatlong220804/rag-banking-assistant/actions/workflows/ci.yml)

Hybrid retrieval with page-level citations, calibrated refusal, and an agent that can query read-only SQL.

> Status: **working prototype** on a synthetic corpus; default path is extractive and needs
> no API key. Metrics are filled only when measured; no invented numbers.

## Problem

Staff need fast, verifiable answers about banking policies: every answer must cite the source page, and the system must refuse when evidence is insufficient.

**Design:** [docs/design/001-ingestion-retrieval.md](docs/design/001-ingestion-retrieval.md) ·
**ADRs:** [docs/adr](docs/adr) ·
**Measured results:** [reports/](reports/)

The design doc has a **Spec vs reality** section listing where the plan diverged from what
was built (no Qdrant, post-hoc held-out split, self-graded judge, Unicode corpus fix).
Also: [eval rubric](docs/eval_rubric.md) · [runbook](docs/runbook.md)

## Quickstart

With `make` (Linux/macOS/CI):

```bash
make setup && make lint && make test
```

On Windows without `make`:

```powershell
.\task.ps1 setup
.\task.ps1 lint
.\task.ps1 test
```

## Layout

```
src/rag/         # ingest, chunk, retrieve, route, answer, generate, cache, trace, metrics
src/agent/       # tools (search_policy, count_facts) and router
src/guardrails/  # injection filter, PII redaction, input length, rate limiter
src/api/         # FastAPI /chat and /health
eval/            # golden set and eval runner
tests/           # unit / integration / regression tests
docs/            # design doc, ADRs, eval rubric, runbook
reports/         # measured ablations and eval results
scripts/         # corpus builder, eval runners, trace summary
```

## Guardrails and tracing

- `/chat` blocks prompt-injection phrasing (`tool: guardrail`), redacts email/phone/card/ID
  from the question, caps input at 500 chars, and rate-limits to 30 requests / 60s per client
  (in-memory, single process).
- Each response carries a `trace_id`; one JSON line per request is appended to
  `logs/traces.jsonl` with retrieval scores, tool, refusal, latency, tokens, and cost when
  `LLM_PRICE_IN_PER_1M` / `LLM_PRICE_OUT_PER_1M` are set.
  Summarize with `python scripts/summarize_traces.py`.
- Repeated normalized queries are served from an in-memory cache; `/health` reports hit rate.
- `POST /chat/stream` returns the validated answer as server-sent events (`meta`, `token`,
  `done`). Grounded context is capped at 4000 chars and output at `LLM_MAX_TOKENS` (512).
  Load test: [reports/load_test.md](reports/load_test.md).

## Metrics

`python scripts/eval_retrieval.py` and `python scripts/eval_answer.py`.

| Metric | Target | Measured |
|---|---|---|
| Recall@5, questions naming a document | >= 0.85 | 0.810 (routed) vs 0.448 (hybrid) |
| Recall@5, questions without a document id | >= 0.85 | 0.806 |
| Citation precision, top-1 | >= 0.90 | 0.525 |
| Refusal on out-of-scope questions | >= 0.80 | 0.60 |
| Judge-human kappa | >= 0.60 | not measured (no LLM key) |

The recall, citation and refusal targets are missed (MRR is 0.628 vs a 0.75 target). The
answerer cites the top-ranked chunk, and the gold evidence often sits at rank 2-5 even when
recall@5 is high, which caps top-1 precision. A post-hoc 80/20 split reports retrieval recall@5
0.792 dev vs 0.875 held-out ([reports/heldout_split.md](reports/heldout_split.md)); tuning
used the full set, so the held-out side is a sanity check, not an untouched holdout.

The corpus PDFs are generated with a Unicode TTF font (Segoe UI / DejaVu) so Vietnamese
diacritics survive text extraction; the golden set has 48 amount and 72 day questions.

## Answer modes

- `extractive` (default): quotes the sentence containing the requested number. Cannot
  hallucinate, so its scores are a floor.
- `grounded`: set `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` and the service generates an
  answer, then rejects it when no citation points at a retrieved chunk.

### Grounded, measured on a local model

`python scripts/eval_grounded.py --limit 130 --judge`, run against
`qwen2.5:7b-instruct` on a local RTX 4070 via Ollama. 642s total, 4.9s per question.

| Metric | Value |
|---|---|
| Answered with a valid citation | 81 / 120 |
| Citation precision (support-checked) | 0.599 |
| Refusal on unanswerable, grounded | 10 / 10 |
| Refusal on unanswerable, extractive | 6 / 10 |
| Judge faithfulness (self-graded, n=81) | 3.32 / 5 |

The judge is the same model that wrote the answers, so 3.32 is a self-grade, not an
independent measure. A 7B model fails the citation check or refuses on 39 of 120 questions
and the guard rejects those answers rather than shipping them; the score is a floor for this
pipeline, not a claim about a stronger model.

## Plan

See [`PLAN.md`](./PLAN.md) for the full depth checklist (core, rigor, production, research) and the milestone-by-milestone execution.
