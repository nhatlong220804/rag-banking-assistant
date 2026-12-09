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

| Metric | Target | Result |
|---|---|---|
| Recall@5 | >= 0.85 | - |
| Citation precision | >= 0.90 | - |
| Refusal accuracy | >= 0.80 | - |
| Judge-human kappa | >= 0.60 | - |

## Plan

See [`PLAN.md`](./PLAN.md) for the full depth checklist (core, rigor, production, research) and the milestone-by-milestone execution.
