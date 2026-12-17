# ADR 001 — Chunking strategy and size

| Field | Value |
|---|---|
| Status | accepted (re-measured on golden v2) |
| Date | 2026-12-17 |
| Deciders | Nguyen Hong Nhat Long |
| Related design doc | docs/design/001-ingestion-retrieval.md |

## Context

The corpus v2 is 61 PDFs / 244 pages of Vietnamese banking policy text. A citation must point
at a page, so a chunk must stay inside one page. Three configurations were measured on the
150-question golden v2 set (`reports/m1-retrieval.md`), with routed retrieval, the
document/product metadata filter (ADR 006, ADR 008) and top-5:

| Config | Chunks | Recall@5 named (n=60) | Recall@5 unnamed (n=60) | MRR (all) |
|---|---|---|---|---|
| fixed-600/80 | 427 | 1.0000 | 1.0000 | 0.8196 |
| heading-600/80 | 453 | 0.9833 | 1.0000 | 0.8167 |
| heading-300/40 | 745 | 0.9500 | 0.9667 | 0.7928 |

Without the metadata filter the same rows are: fixed routed-no-filter 0.6000 / 0.9000 /
0.6850; heading 0.5667 / 0.9000 / 0.6572; heading-300 0.3500 / 0.8667 / 0.5119. The
comparison is after the corpus was rebuilt with a Unicode font, chunking-agnostic support
grading (`src/rag/golden.py`), and the v2 unambiguous questions.

## Options

| Option | Pros | Cons | Why not chosen |
|---|---|---|---|
| Fixed 600/80 | Best routed MRR (0.820), fewest chunks, 1.000 both halves | Cuts through sections; no section label | **Chosen** |
| Heading-aware 600/80 | Keeps section label | Named recall 0.983, MRR 0.817 | Slightly lower on both |
| Heading-aware 300/40 | Smaller context per chunk | Named recall 0.950, more chunks (745) | Too small |
| Semantic breakpoints | Could align to topic shifts | Not implemented; needs extra embedding pass | Deferred |

## Decision

Use fixed-size chunking with size 600 characters and overlap 80. Page product metadata from
the manifest is carried on every chunk so the router can filter by exact product name.

## Consequences

- Positive: page-level citation works through `chunk_id = {doc_id}:p{page}:c{idx}`; fewer
  chunks than heading; furniture cleaning keeps repeated body paragraphs (first 2 / last 1
  non-empty lines only are inspected).
- Negative (accepted trade-off): chunks carry no section label, and a long section can be cut
  mid-sentence by the 600-char window; markdown tables stay as text, not parsed into cells.
- What becomes harder later: changing chunk size invalidates every supporting-chunk lookup.

## Revisit trigger

Reopen if real user questions without a document/product name lower unnamed recall below
0.85, if a corpus with scanned PDFs / large tables shows table answers failing after
retrieval succeeds, or if section metadata becomes required for prompts and citations.
