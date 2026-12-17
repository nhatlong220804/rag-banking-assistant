# Bug log

Issues found while building and measuring. Dates are 2026-12-17 unless noted.

## Fixed

| Issue | Symptom | Fix |
|---|---|---|
| PDF text lost Vietnamese diacritics | Helvetica in `insert_textbox` turned `đ`, `ồ`, `ộ`, ... into `?`; golden amount regex found 0 facts | Switched `scripts/build_corpus.py` to a Unicode TTF (Segoe UI / DejaVu; `fonts-dejavu-core` in Docker/CI), fixed the amount regex and rebuilt reports |
| Retrieval compared gold ids from a different chunking config | Heading-generated `gold` ids were matched against fixed chunks, comparing different spans | Added text-span support grading; later replaced by golden v2 target-document + family-cue + whole-fact matching (ADR 007) |
| Cache key included a `k\|` prefix before normalization | Different spacing/case around the query missed the cache | Normalize the query before building the cache key (`src/agent/tools.py`) |
| LLM timeout/error propagated out of `/chat` | A model failure returned 500 instead of an answer | `Tools.search_policy` catches the error and answers extractively with `mode="extractive_fallback"` |
| Missing SQLite fact DB returned 500 | `/chat` count question crashed the request | `/chat` returns 503 `fact_database_missing` |
| Load test reported 429s as generic errors | Requests hit the 30/60s guardrail | Load test reports `rate_limited` separately; rate limit configurable via `RATE_LIMIT`, `RATE_WINDOW_SECONDS` |
| No held-out split in golden set | All metrics were computed on the full set | Added a deterministic post-hoc 80/20 `split` field; reports show both sides |
| Named document id routed to BM25 but not filtered | Named questions retrieved chunks from other documents; named recall 0.810, MRR 0.628 on v1 | Added `router.doc_id(query)` and `HybridIndex.search(..., doc_id=...)` (ADR 006) |
| V1 golden questions were ambiguous and graded substring-wise | A section could contain several random values; `1` matched `10`; unnamed questions had multiple valid answers; citation precision capped at 0.592 and rescoring leniently gave trivial 1.0 | Rebuilt corpus v2 (unique product per doc, one value per fact family) and golden v2 (150 unambiguous questions, 6 families, 30 unanswerable) with token-aware grading (ADR 007) |
| Repeated body paragraphs were removed as page furniture | With one fixed value per document, identical fee/duration sentences appeared on most pages and `clean_pages` deleted them | Only the first 2 and last 1 non-empty lines are inspected as furniture candidates; added a test |
| Retrieval fusion ranked unnamed product questions poorly | Equal-weight RRF unnamed MRR 0.755 on v2; product names were ignored by routing | Min-max normalised fusion (BM25 0.6 / dense 0.4) and product-name-to-document filter (ADR 008) |
| Extractive answer quoted a sentence with any digit | A days question could return an amount sentence; income question could return a limit sentence | Sentence selection now prefers the requested unit (`ngày` / `đồng`) and highest question-token overlap |
| Overlap-only refusal let out-of-scope questions pass | Boilerplate words gave overlap >= 0.3; refusal was 8/30 on v2 unanswerable | Added the entity gate (known doc id or exact product) + overlap 0.3; refusal 30/30 (ADR 004) |

## Open

| Issue | Evidence | Impact | Next step |
|---|---|---|---|
| Golden v2 is templated and every answerable question names an entity | reports/m1-retrieval.md (`routed-no-filter` 0.600 / 0.900 vs filtered 1.000 / 1.000) | Headline numbers overstate real-question accuracy | Build a real question set; tune entity gate for base-product questions |
| Base-product questions are refused | ADR 004; 12 variants share a base name with different values | Generic user questions get a refusal instead of a disambiguation question | Echo the matching product options or allow a family search with ambiguity note |
| Grounded and rewrite reports are legacy corpus v1 | reports/m3-grounded.md, reports/rewrite.md have legacy banners | Grounded precision 0.599, refusal 10/10, faithfulness 3.32/5, rewrite deltas are not comparable to v2 | Re-run both scripts with an LLM on corpus v2 |
| Judge–human kappa not measured | docs/human_eval.csv prepared (30 rows, rule stand-in judge, blank human_score) | Cannot trust judge faithfulness until calibrated | Fill human_score, run `scripts/kappa.py` |
| Refusal threshold tuned on the same 30 unanswerable questions | reports/m2-answer.md | 1.000 refusal is optimistic | Build a second unanswerable set; measure false-refusal rate on entity-named out-of-scope questions |
| Streaming does not stream model tokens | `/chat/stream` validates first | First-token latency equals full-answer latency | Citation guard requires the full reply; revisit if streaming-safe verifier exists |
| Rate limiter and query cache are in-process | `src/guardrails/limits.py`, `src/rag/cache.py` | Not shared across multiple workers | Move to a shared store if running more than one worker |
