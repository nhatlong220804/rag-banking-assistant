# Production RAG + Agent — Banking Policy Assistant

[![ci](https://github.com/nhatlong220804/rag-banking-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/nhatlong220804/rag-banking-assistant/actions/workflows/ci.yml)

Hybrid retrieval with page-level citations, calibrated refusal, and an agent that can query read-only SQL.

> Status: **skeleton** - implementation follows [`PLAN.md`](./PLAN.md).
> Metrics are filled only when measured; no invented numbers.

## Problem

Staff need fast, verifiable answers about banking policies: every answer must cite the source page, and the system must refuse when evidence is insufficient.

## Design docs

This project is written **spec-first**. Start from
[`docs/design/000-template.md`](docs/design/000-template.md) and
[`docs/adr/000-template.md`](docs/adr/000-template.md); the first real design doc is due in
M1, and it gets a "Spec vs reality" section after measurement. Quality bar:
`projects/SPEC_TRACK.md`.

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
src/ingest/      # parse, clean, chunk, index
src/retrieve/    # hybrid retrieval, rerank, query rewrite
src/generate/    # prompt, citation, refusal, verifier
src/agent/       # tools and router
eval/            # golden set and eval runner
tests/           # unit / integration / regression tests
docs/            # architecture, ADR, runbook
reports/         # measured ablations and eval results
```

## Metrics

`python scripts/eval_retrieval.py` and `python scripts/eval_answer.py`.

| Metric | Target | Measured |
|---|---|---|
| Recall@5, questions naming a document | >= 0.85 | 0.566 (routed) vs 0.208 (hybrid) |
| Recall@5, questions without a document id | >= 0.85 | 0.910 |
| Citation precision, top-1 | >= 0.90 | 0.525 |
| Refusal on out-of-scope questions | >= 0.80 | 0.70 |
| Judge-human kappa | >= 0.60 | not measured (no LLM key) |

The citation target is missed. The answerer cites the top-ranked chunk, and the gold
evidence often sits at rank 2-5 even when recall@5 is high, which caps top-1 precision.

## Answer modes

- `extractive` (default): quotes the sentence containing the requested number. Cannot
  hallucinate, so its scores are a floor.
- `grounded`: set `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` and the service generates an
  answer, then rejects it when no citation points at a retrieved chunk.

### Grounded, measured on a local model

`python scripts/eval_grounded.py --limit 130 --judge`, run against
`qwen2.5:7b-instruct` on a local RTX 4070 via Ollama. 560s total, 4.3s per question.

| Metric | Value |
|---|---|
| Answered with a valid citation | 86 / 120 |
| Citation precision (support-checked) | 0.692 |
| Refusal on unanswerable, grounded | 10 / 10 |
| Refusal on unanswerable, extractive | 7 / 10 |
| Judge faithfulness (self-graded, n=86) | 2.93 / 5 |

The judge is the same model that wrote the answers, so 2.93 is a self-grade, not an
independent measure. A 7B model hallucinates on 14 of 120 questions and the citation
check rejects those answers rather than shipping them; the score is a floor for this
pipeline, not a claim about a stronger model.

## Plan

See [`PLAN.md`](./PLAN.md) for the full depth checklist (core, rigor, production, research) and the milestone-by-milestone execution.
