# Production RAG + Agent — Banking Policy Assistant

Hybrid retrieval with page-level citations, calibrated refusal, and an agent that can query read-only SQL.

> Status: **skeleton** — implementation follows [`PLAN.md`](./PLAN.md).
> Metrics below are filled only when measured; no invented numbers.

## Problem

Staff need fast, verifiable answers about banking policies: every answer must cite the source page, and the system must refuse when evidence is insufficient.

## Quickstart

```bash
make setup
make lint
make test
```

## Layout

```
src/            # package code
tests/          # unit / integration / contract tests
docs/           # architecture, ADR, runbook, model card
reports/        # measured results (metrics, ablations, load tests)
.github/        # CI
```

## Metrics

| Metric | Result | Notes |
|---|---|---|
| _fill after measuring_ | — | — |

## Plan

See [`PLAN.md`](./PLAN.md) for the full 4-level depth checklist (core → rigor →
production → research) and the week-by-week execution.
