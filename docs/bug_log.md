# Bug log

Issues found while building and measuring. Dates are 2026-12-17 unless noted.

## Fixed

| Issue | Symptom | Fix |
|---|---|---|
| Cache key included a `k\|` prefix before normalization | Different spacing/case around the query missed the cache; test showed two answerer calls | Normalize the query before building the cache key (`src/agent/tools.py`) |
| LLM timeout/error propagated out of `/chat` | A model failure returned 500 instead of an answer | `Tools.search_policy` catches the error and answers extractively with `mode="extractive_fallback"` |
| Missing SQLite fact DB returned 500 | `/chat` count question crashed the request | `/chat` returns 503 `fact_database_missing` |
| Load test reported 429s as generic errors | 100 requests hit the 30/60s guardrail; report showed 70%–100% error rate | Load test now reports `rate_limited` separately; rate limit configurable via `RATE_LIMIT`, `RATE_WINDOW_SECONDS` |
| No held-out split in golden set | All metrics were computed on the full 130 questions | Added a deterministic post-hoc 80/20 `split` field (96 dev / 24 held-out answerable); `reports/heldout_split.md`, `reports/m2-answer.md` report both sides. Caveat: tuning already used the full set |

## Open

| Issue | Evidence | Impact | Next step |
|---|---|---|---|
| Golden `AMOUNT` regex expects dot thousands while PDF text uses commas | `eval/golden.jsonl` types are only `days` and `unanswerable` | Amount questions are not represented as their own type; golden set is skewed | Fix regex in `scripts/build_eval.py`, rebuild golden, rerun all eval scripts |
| Named-doc recall@5 0.566 vs target 0.85 | reports/m1-retrieval.md | Questions naming a document are often not retrieved in top 5 | Reranker lifts to 0.604 but drops unnamed to 0.821; needs a better hybrid/router |
| Citation precision 0.525 extractive / 0.692 grounded vs target 0.90 | reports/m2-answer.md, reports/m3-grounded.md | Cited chunk may not be the best supporting chunk (top-1 citation cap) | Rank supporting chunks by answer-hint overlap; consider top-k citations |
| Refusal threshold tuned on the same 10 unanswerable questions | reports/m2-answer.md | 0.70 refusal accuracy is optimistic | Build a second unanswerable set; measure false-refusal rate |
| Judge–human kappa not measured | docs/eval_rubric.md | Faithfulness 2.93/5 is self-graded, not independent | Fill 30 rows in `docs/human_eval.csv` then run `scripts/kappa.py` |
| Streaming does not stream model tokens | `/chat/stream` validates first | First-token latency equals full-answer latency | Citation guard requires the full reply; revisit if a streaming-safe verifier exists |
| Rate limiter and query cache are in-process | `src/guardrails/limits.py`, `src/rag/cache.py` | Not shared across multiple workers | Move to a shared store if running more than one worker |
