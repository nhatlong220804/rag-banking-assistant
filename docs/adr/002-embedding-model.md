# ADR 002 — Embedding model

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

The corpus is Vietnamese, the machine has no GPU, and the default path must run without an
API key. Dense retrieval must therefore be local and multilingual. Measured on the 120
answerable golden questions with fixed-600/80 chunks and routed retrieval
(`reports/embedding_benchmark.md`, `reports/m1-retrieval.md`):

| Model | Dim | Size GB | Index build s | Recall@5 named | Recall@5 unnamed | MRR | ms/query |
|---|---|---|---|---|---|---|---|
| `paraphrase-multilingual-MiniLM-L12-v2` | 384 | 0.22 | 19.5 | 0.9828 | 0.8065 | 0.7013 | 29.9 |
| `minishlab/potion-multilingual-128M` | 256 | 0.51 | 0.3 | 0.9828 | 0.7742 | 0.6731 | 1.4 |
| `paraphrase-multilingual-mpnet-base-v2` | 768 | 1.00 | 84.6 | 0.9828 | 0.7419 | 0.6514 | 82.9 |

Mode comparison for the chosen model (`reports/m1-retrieval.md`, fixed-600/80):

| Mode | Recall@5 named (n=58) | Recall@5 unnamed (n=62) | MRR (all) |
|---|---|---|---|
| bm25 | 0.8103 | 0.7097 | 0.5999 |
| dense (`paraphrase-multilingual-MiniLM-L12-v2`) | 0.1207 | 0.7903 | 0.3026 |
| hybrid (RRF) | 0.4483 | 0.8065 | 0.4271 |

The dense model is what makes paraphrase questions work (0.790 vs 0.710 unnamed), while it
is weak on document ids (0.121 named). That is why the router sends identifier questions to
BM25. MiniLM keeps the best unnamed recall and MRR of the three models; potion is ~5x faster
per query but loses 0.03 unnamed recall, and mpnet is slower and loses 0.06 unnamed recall.

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| `paraphrase-multilingual-MiniLM-L12-v2` via fastembed | Local, CPU, offline, best unnamed recall 0.806 and MRR 0.701 of 3 measured; 0.22 GB | ~29.9 ms/query vs 1.4 ms for potion; 19.5 s index build | **Chosen** |
| `minishlab/potion-multilingual-128M` | 1.4 ms/query, 0.3 s index build | Unnamed recall 0.774 | Faster but lower recall and MRR |
| `paraphrase-multilingual-mpnet-base-v2` | 768 dim, bigger model | 84.6 s index build, 82.9 ms/query, unnamed recall 0.742 (lower than MiniLM) | Slower and not better |
| BM25 only | No model download, fastest | Unnamed recall 0.710 | Misses paraphrases |
| Hosted multilingual embedding API | Likely higher recall | Needs a key and budget; breaks offline default | Rejected for the default path |
| Fine-tuned Vietnamese embedding | Could improve domain recall | No labelled data, no GPU | Out of scope (L4) |

## Decision

Use `paraphrase-multilingual-MiniLM-L12-v2` through fastembed for dense retrieval. All three
models run locally, so API cost per query is $0; MiniLM wins unnamed recall (0.806 vs 0.774
potion vs 0.742 mpnet) and MRR (0.701) at 0.22 GB.

## Consequences

- Positive: offline default, deterministic index built at startup in ~20 s, 0.806 unnamed
  recall combined with BM25 in hybrid mode.
- Negative (accepted trade-off): ~29.9 ms/query is slower than potion's 1.4 ms; hosted
  embedding options were not measured; dense cannot use document identifiers, so routing is
  mandatory.
- What becomes harder later: swapping the model requires re-embedding the index and re-running
  `scripts/eval_retrieval.py` and `scripts/eval_embeddings.py`.

## Revisit trigger

Reopen if unnamed recall@5 drops below 0.85 on real questions, or if a faster model matches
MiniLM's 0.806 unnamed recall on the same golden set (potion is ~5x faster but 0.03 lower).
