# ADR 002 — Embedding model

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

The corpus is Vietnamese, the machine has no GPU, and the default path must run without an
API key. Dense retrieval must therefore be local and multilingual. Measured on the golden
set with heading-600/80 chunks (`reports/m1-retrieval.md`):

| Mode | Recall@5 named (n=53) | Recall@5 unnamed (n=67) | MRR (all) |
|---|---|---|---|
| bm25 | 0.5660 | 0.7313 | 0.3082 |
| dense (`paraphrase-multilingual-MiniLM-L12-v2`) | 0.0000 | 0.8955 | 0.3558 |
| hybrid (RRF) | 0.2075 | 0.9104 | 0.3761 |

The dense model is what makes paraphrase questions work (0.896 vs 0.731 unnamed), while it
cannot match a document id at all (0.000 named). That is why the router sends identifier
questions to BM25.

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` via fastembed | Local, CPU, offline, multilingual, no API cost | Weaker than larger models on hard Vietnamese paraphrase; single-model evidence | **Chosen** |
| BM25 only | No model download, fastest | Unnamed recall 0.731 | Misses paraphrases |
| Hosted multilingual embedding API | Likely higher recall | Needs a key and budget; breaks offline default | Rejected for the default path |
| Fine-tuned Vietnamese embedding | Could improve domain recall | No labelled data, no GPU | Out of scope (L4) |

## Decision

Use `paraphrase-multilingual-MiniLM-L12-v2` through fastembed for dense retrieval. No
embedding API is called, so cost per query is $0 on the default path. The 3-model benchmark
planned in PLAN.md was not run; this ADR records a one-model decision with the gap stated.

## Consequences

- Positive: offline default, deterministic index built at startup, 0.896 unnamed recall
  combined with BM25 in hybrid mode.
- Negative (accepted trade-off): no latency/cost comparison to a stronger model; dense cannot
  use document identifiers, so routing is mandatory.
- What becomes harder later: swapping the model requires re-embedding the index and re-running
  `scripts/eval_retrieval.py`.

## Revisit trigger

Reopen if unnamed recall@5 drops below 0.85 on real questions, or when at least two
Vietnamese-friendly alternatives are measured on the same golden set with latency and cost.
