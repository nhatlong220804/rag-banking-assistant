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

| Config | Chunks | Recall@5 named (n=53) | Recall@5 unnamed (n=67) | MRR (all) |
|---|---|---|---|---|
| fixed-600/80 | 303 | 0.4717 | 0.9254 | 0.3967 |
| heading-600/80 | 330 | 0.5660 | 0.9104 | 0.4261 |
| heading-300/40 | 522 | 0.0566 | 0.8507 | 0.3382 |

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| Fixed 600/80 | Simplest, fewer chunks | Cuts through sections; named recall 0.472 | Lower recall and no section metadata |
| Heading-aware 600/80 | Keeps section label; best named recall and MRR | 27 more chunks; still splits long sections | **Chosen** |
| Heading-aware 300/40 | Smaller context per chunk | Named recall collapses to 0.057; almost doubles chunks | Too small for identifier queries |
| Semantic breakpoints | Could align to topic shifts | Not implemented; needs extra embedding pass | Deferred; no measurement to justify it |

## Decision

Use heading-aware chunking with size 600 characters and overlap 80. It gives the best routed
recall (0.566 named / 0.910 unnamed) and the best MRR (0.426) among the measured configurations,
and it carries the section heading into retrieval and prompts.

## Consequences

- Positive: page-level citation works through `chunk_id = {doc_id}:p{page}:c{idx}`; section
  text is available to the answerer.
- Negative (accepted trade-off): a long section can still be split mid-sentence by the 600-char
  window; markdown tables are kept as text, not parsed into cells.
- What becomes harder later: changing chunk size invalidates every chunk id in the golden set.

## Revisit trigger

Reopen if unnamed recall@5 falls below 0.85 on real user questions, or if a corpus with
scanned PDFs / large tables shows table answers failing after retrieval succeeds.
