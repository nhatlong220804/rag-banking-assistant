# ADR 002 — Embedding model

| Field | Value |
|---|---|
| Status | accepted (re-measured on golden v2) |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

The corpus is Vietnamese, the machine has no GPU, and the default path must run without an
API key. Dense retrieval must therefore be local and multilingual. Measured on the 120
answerable golden v2 questions with fixed-600/80 chunks (427 chunks), routed retrieval with
the document/product filter (`reports/embedding_benchmark.md`):

| Model | Dim | Size GB | Index build s | Recall@5 named | Recall@5 unnamed | MRR | ms/query | p95 ms |
|---|---|---|---|---|---|---|---|---|
| `paraphrase-multilingual-MiniLM-L12-v2` | 384 | 0.22 | 25.0 | 1.0000 | 1.0000 | 0.8196 | 35.3 | 80.3 |
| `minishlab/potion-multilingual-128M` | 256 | 0.51 | 0.3 | 1.0000 | 1.0000 | 0.8036 | 2.1 | 2.8 |
| `paraphrase-multilingual-mpnet-base-v2` | 768 | 1.00 | 109.8 | 1.0000 | 1.0000 | 0.8112 | 104.6 | 238.2 |

Because the metadata filter narrows candidates to one document, all three models tie on
named/unnamed recall; the tie-break is MRR, then latency and model size. Without the filter,
mode comparison on fixed-600/80 is in `reports/m1-retrieval.md` (BM25 0.600 / 0.917, MRR
0.649; dense 0.117 / 0.617, MRR 0.260; hybrid 0.500 / 0.900, MRR 0.640).

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| `paraphrase-multilingual-MiniLM-L12-v2` via fastembed | Local, CPU, offline, best MRR 0.8196 of 3 measured; 0.22 GB | ~35 ms/query vs 2.1 ms for potion; 25 s index build | **Chosen** |
| `minishlab/potion-multilingual-128M` | 2.1 ms/query, 0.3 s build | MRR 0.8036 | Faster but lower MRR |
| `paraphrase-multilingual-mpnet-base-v2` | 768 dim, larger model | 110 s build, 105 ms/query, MRR 0.8112 | Slower and not better |
| BM25 only | No model download, fastest | Unnamed 0.917 vs 1.000 with filter; no dense signal | Misses paraphrases on real questions |
| Hosted multilingual embedding API | Likely higher recall | Needs a key and budget; breaks offline default | Rejected for the default path |
| Fine-tuned Vietnamese embedding | Could improve domain recall | No labelled data, no GPU | Out of scope (L4) |

## Decision

Use `paraphrase-multilingual-MiniLM-L12-v2` through fastembed for dense retrieval. All three
models run locally, so API cost per query is $0; MiniLM has the best MRR on both the no-filter
ablation and the filtered run at 0.22 GB.

## Consequences

- Positive: offline default, deterministic index built at startup in ~25 s; 1.000 unnamed
  recall combined with BM25 in hybrid mode.
- Negative (accepted trade-off): ~35 ms/query is slower than potion's ~2 ms; dense is weak on
  exact identifiers without routing/filtering; hosted embedding options were not measured.
- What becomes harder later: swapping the model requires re-embedding the index and re-running
  `scripts/eval_retrieval.py` and `scripts/eval_embeddings.py`.

## Revisit trigger

Reopen if a real non-templated question set shows unnamed recall below 0.85, or if a faster
model matches MiniLM's MRR on the same golden set without relying on the metadata filter.
