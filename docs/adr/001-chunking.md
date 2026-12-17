# ADR 001 — Chunking strategy and size

| Field | Value |
|---|---|
| Status | accepted |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

The corpus is 61 PDFs / 247 pages of Vietnamese banking policy text. A citation must point at
a page, so a chunk must stay inside one page and ideally one section. Three configurations
were measured on the 130-question golden set (`reports/m1-retrieval.md`), with routed
retrieval (identifier queries to BM25, others to hybrid):

| Config | Chunks | Recall@5 named (n=58) | Recall@5 unnamed (n=62) | MRR (all) |
|---|---|---|---|---|
| fixed-600/80 | 302 | 0.9828 | 0.8065 | 0.7013 |
| heading-600/80 | 328 | 0.9655 | 0.8065 | 0.6400 |
| heading-300/40 | 509 | 0.8448 | 0.7097 | 0.4976 |

These numbers were measured after the corpus was rebuilt with a Unicode font (the earlier
Helvetica PDFs had Vietnamese diacritics replaced by `?`, which changed BM25 tokenization)
and with chunking-agnostic support-id grading (`src/rag/golden.py`).

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| Fixed 600/80 | Best routed recall (0.983 / 0.806) and MRR (0.701); fewest chunks | Cuts through sections; no section label | **Chosen** |
| Heading-aware 600/80 | Keeps section label | Named recall 0.966, unnamed 0.806, MRR 0.640 | Lower named recall and MRR |
| Heading-aware 300/40 | Smaller context per chunk | Named recall 0.845; 509 chunks | Too small for identifier queries |
| Semantic breakpoints | Could align to topic shifts | Not implemented; needs extra embedding pass | Deferred; no measurement to justify it |

## Decision

Use fixed-size chunking with size 600 characters and overlap 80. On the clean-text golden set
(with the doc-id metadata filter, ADR 006) it gives the best routed recall (0.983 named / 0.806
unnamed) and the best MRR (0.701) of the three measured configurations. Heading-aware chunking was the choice on the earlier corrupted
corpus; it was not kept after re-measurement.

## Consequences

- Positive: page-level citation works through `chunk_id = {doc_id}:p{page}:c{idx}`; fewer
  chunks (302) and simpler chunk boundaries.
- Negative (accepted trade-off): chunks carry no section label, and a long section can be cut
  mid-sentence by the 600-char window; markdown tables stay as text, not parsed into cells.
- What becomes harder later: changing chunk size invalidates every chunk id in the golden set.

## Revisit trigger

Reopen if unnamed recall@5 falls below 0.85 on real user questions, if a corpus with scanned
PDFs / large tables shows table answers failing after retrieval succeeds, or if section
metadata becomes required for prompts and citations.
