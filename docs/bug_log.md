# Bug log

Issues found while building and measuring. Dates are 2026-12-17 unless noted.

## Fixed

| Issue | Symptom | Fix |
|---|---|---|
| PDF text lost Vietnamese diacritics | Helvetica in `insert_textbox` turned `đ`, `ồ`, `ộ`, ... into `?`; golden amount regex found 0 facts | Switched `scripts/build_corpus.py` to a Unicode TTF (Segoe UI / DejaVu; `fonts-dejavu-core` in Docker/CI), fixed the amount regex (`[.,]` thousands), rebuilt corpus + golden (48 amount / 72 days) and re-ran all reports; default chunking moved to fixed-600/80 after re-measurement |
| Retrieval compared gold ids from a different chunking config | Heading-generated `gold` ids were matched against fixed chunks, comparing different spans | Added `src/rag/golden.py` `support_ids` (answer hint + doc match) and re-measured retrieval, held-out, CI, embeddings and rewrite |
| Cache key included a `k\|` prefix before normalization | Different spacing/case around the query missed the cache; test showed two answerer calls | Normalize the query before building the cache key (`src/agent/tools.py`) |
| LLM timeout/error propagated out of `/chat` | A model failure returned 500 instead of an answer | `Tools.search_policy` catches the error and answers extractively with `mode="extractive_fallback"` |
| Missing SQLite fact DB returned 500 | `/chat` count question crashed the request | `/chat` returns 503 `fact_database_missing` |
| Load test reported 429s as generic errors | 100 requests hit the 30/60s guardrail; report showed 70%–100% error rate | Load test now reports `rate_limited` separately; rate limit configurable via `RATE_LIMIT`, `RATE_WINDOW_SECONDS` |
| No held-out split in golden set | All metrics were computed on the full 130 questions | Added a deterministic post-hoc 80/20 `split` field (96 dev / 24 held-out answerable); `reports/heldout_split.md`, `reports/m2-answer.md` report both sides. Caveat: tuning already used the full set |
| Named document id routed to BM25 but not filtered | Named-document questions retrieved chunks from other documents; named recall 0.810, MRR 0.628 | Added `router.doc_id(query)` and `HybridIndex.search(..., doc_id=...)`; answerers, rewrite and eval scripts pass the filter. Named recall 0.983, MRR 0.701, citation precision 0.525 → 0.592; CI floor 0.73 → 0.80 (ADR 006) |

## Open

| Issue | Evidence | Impact | Next step |
|---|---|---|---|
| Recall@5 unnamed 0.806 vs target 0.85; MRR 0.701 vs 0.75 | reports/m1-retrieval.md | Named half is now 0.983 after the doc-id filter; the unnamed half (paraphrase, no id) is the remaining bottleneck | Build non-templated questions; measure reranker on the full set or a faster reranker |
| Citation precision 0.592 extractive / 0.599 grounded vs target 0.90 | reports/m2-answer.md, reports/m3-grounded.md | Templated questions have multiple valid values per section in one document, and extractive cites only the top chunk | Disambiguate questions (real question set), rank supporting chunks by answer-hint overlap, consider top-k citations |
| Unnamed questions are ambiguous within the golden set | A section can contain several random fee/limit/day paragraphs, so a cited chunk can be valid yet not match the sampled `answer_hint` | Citation precision is a lower bound for unnamed questions | Regenerate questions that name the fact type/value or grade any matching-section fact |
| Refusal threshold tuned on the same 10 unanswerable questions | reports/m2-answer.md | 0.60 refusal accuracy at overlap 0.3 is optimistic | Build a second unanswerable set; measure false-refusal rate |
| Judge–human kappa not measured | docs/eval_rubric.md | Faithfulness 3.32/5 is self-graded, not independent | Fill 30 rows in `docs/human_eval.csv` then run `scripts/kappa.py` |
| Streaming does not stream model tokens | `/chat/stream` validates first | First-token latency equals full-answer latency | Citation guard requires the full reply; revisit if a streaming-safe verifier exists |
| Rate limiter and query cache are in-process | `src/guardrails/limits.py`, `src/rag/cache.py` | Not shared across multiple workers | Move to a shared store if running more than one worker |
