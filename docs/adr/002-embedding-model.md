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
answerable golden questions with heading-600/80 chunks and routed retrieval
(`reports/embedding_benchmark.md`, `reports/m1-retrieval.md`):

| Model | Dim | Size GB | Index build s | Recall@5 named | Recall@5 unnamed | MRR | ms/query |
|---|---|---|---|---|---|---|---|
| `paraphrase-multilingual-MiniLM-L12-v2` | 384 | 0.22 | 22.0 | 0.5660 | 0.9104 | 0.4261 | 40.3 |
| `minishlab/potion-multilingual-128M` | 256 | 0.51 | 0.4 | 0.5660 | 0.7463 | 0.3053 | 1.4 |
| `paraphrase-multilingual-mpnet-base-v2` | 768 | 1.00 | 229.9 | 0.5660 | 0.8806 | 0.3717 | 99.9 |

Mode comparison for the chosen model (`reports/m1-retrieval.md`):

| Mode | Recall@5 named (n=53) | Recall@5 unnamed (n=67) | MRR (all) |
|---|---|---|---|
| bm25 | 0.5660 | 0.7313 | 0.3082 |
| dense (`paraphrase-multilingual-MiniLM-L12-v2`) | 0.0000 | 0.8955 | 0.3558 |
| hybrid (RRF) | 0.2075 | 0.9104 | 0.3761 |

The dense model is what makes paraphrase questions work (0.896 vs 0.731 unnamed), while it
cannot match a document id at all (0.000 named). That is why the router sends identifier
questions to BM25. MiniLM keeps the best unnamed recall and MRR of the three models; potion
is ~30x faster per query but loses 0.16 unnamed recall, and mpnet is slower and slightly
worse on unnamed recall.

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| `paraphrase-multilingual-MiniLM-L12-v2` via fastembed | Local, CPU, offline, best unnamed recall 0.910 and MRR 0.426 of 3 measured; 0.22 GB | ~40 ms/query vs 1.4 ms for potion; weaker than potion on speed only | **Chosen** |
| `minishlab/potion-multilingual-128M` | 1.4 ms/query, 0.4 s index build | Unnamed recall drops to 0.746 | Faster but loses paraphrase recall |
| `paraphrase-multilingual-mpnet-base-v2` | 768 dim, bigger model | 230 s index build, 99.9 ms/query, unnamed recall 0.881 (lower than MiniLM) | Slower and not better |
| BM25 only | No model download, fastest | Unnamed recall 0.731 | Misses paraphrases |
| Hosted multilingual embedding API | Likely higher recall | Needs a key and budget; breaks offline default | Rejected for the default path |
| Fine-tuned Vietnamese embedding | Could improve domain recall | No labelled data, no GPU | Out of scope (L4) |

## Decision

Use `paraphrase-multilingual-MiniLM-L12-v2` through fastembed for dense retrieval. All three
models run locally, so API cost per query is $0; MiniLM wins unnamed recall (0.910 vs 0.881
mpnet vs 0.746 potion) and MRR (0.426) at 0.22 GB.

## Consequences

- Positive: offline default, deterministic index built at startup in ~22 s, 0.910 unnamed
  recall combined with BM25 in hybrid mode.
- Negative (accepted trade-off): ~40 ms/query is far slower than potion's 1.4 ms; hosted
  embedding options were not measured; dense cannot use document identifiers, so routing is
  mandatory.
- What becomes harder later: swapping the model requires re-embedding the index and re-running
  `scripts/eval_retrieval.py` and `scripts/eval_embeddings.py`.

## Revisit trigger

Reopen if unnamed recall@5 drops below 0.85 on real questions, or if a faster model matches
MiniLM's 0.910 unnamed recall on the same golden set (potion is 30x faster but 0.16 lower).
