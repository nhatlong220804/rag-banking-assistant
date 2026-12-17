# Runbook

## Service

- Start: `docker compose up --build` or `make serve` (Windows: `.\task.ps1 serve`).
- Health: `GET /health` returns `status`, `chunks`, `documents`, `llm_configured`, `cache`, `error`.
- Chat: `POST /chat` with `{"question": "..."}`; response carries `answer`, `citations`,
  `tool`, `refused`, `mode`, `trace_id`.
- Default mode is extractive (no key needed). Set `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`
  to switch to grounded generation; set `LLM_PRICE_IN_PER_1M` / `LLM_PRICE_OUT_PER_1M` to log
  cost per query.
- Traces: appended as JSON lines to `logs/traces.jsonl` (override with `TRACE_LOG`).
  Summary: `python scripts/summarize_traces.py --path logs/traces.jsonl`.
- Load test against a running server: `python scripts/load_test.py --url http://127.0.0.1:8000
  --concurrency 20,50 --requests 60`; writes `reports/load_test.md`. Raise `RATE_LIMIT` first
  to measure raw capacity instead of the guardrail.

## Failure scenarios

| Scenario | Detection | Action |
|---|---|---|
| Corpus missing / unreadable | `/health` `status: degraded`, `error` set; `/chat` 503 `corpus_not_loaded` | Rebuild corpus: `python scripts/build_corpus.py && python scripts/build_sqlite.py`, restart container |
| Vector index not built | `status: degraded` (index is built in lifespan from corpus) | Check corpus exists and embedding model can load (`HF_HOME` writable); there is no separate Qdrant service in this repo |
| LLM API timeout or error | Response `mode: extractive_fallback`; trace shows the same | Service keeps answering from the extractive path. If fallback is frequent, check the LLM endpoint/key or unset `LLM_BASE_URL`/`LLM_API_KEY`/`LLM_MODEL` and restart |
| Bad or hallucinated model answer | `mode: grounded`, `refused: true` with `answer had no valid citation` in logs; check trace | Expected behaviour: citation guard rejected it. If frequent, lower model temperature or inspect retrieved chunks |
| Prompt injection in user question | Response `tool: guardrail`, `refused: true`; trace `tool=guardrail` | Expected. If a benign question is blocked, loosen the pattern in `src/guardrails/injection.py` and add a test |
| Prompt injection inside a PDF | Trace shows normal answer/refusal; system prompt tells the model document text is data | Verify no uncited answer passes; add pattern to `scripts/build_corpus.py` only for tests |
| PII in question | Redacted in tool input and trace (`[EMAIL]`, `[PHONE]`, `[CARD]`, `[ID]`) | Expected. If a format leaks, add a regex and a test in `tests/test_guardrails.py` |
| Rate limit | 429 `rate_limited`; `/health` shows `rate_limit` | In-memory limiter: default 30 requests / 60s per client host, single process. Tune with `RATE_LIMIT` / `RATE_WINDOW_SECONDS`, or change `RateLimiter` defaults in `src/guardrails/limits.py`. Restart resets it |
| `count_facts` database missing | `/chat` returns 503 `fact_database_missing` | Run `python scripts/build_sqlite.py`, restart |
| Cache stale after corpus change | `/health` `cache.hit_rate` remains high for old questions | Restart the service; cache is in-memory and cleared on restart |

## Alerts to add in deployment

- `/health` not `ok` for 2 consecutive checks.
- p95 `/chat` latency above 3000 ms (non-streaming target).
- Refusal rate jump above 50% on answerable traffic, or any spike in `tool=guardrail`.
- 5xx rate above 1% (currently includes LLM timeout and missing SQL DB).
- 429 rate sustained above 5% of requests.

## Rollback

1. Redeploy the previous image tag (release workflow publishes `ghcr.io/<repo>:<tag>` and
   `:latest`).
2. Or `git revert <commit>` on `main`, then rebuild. The corpus and SQLite DB are generated
   from scripts at build time; nothing persistent needs migration.
3. After rollback, verify `GET /health` is `ok` and `/chat` returns a citation for a known
   question.

## Known gaps

- LLM errors silently switch to extractive mode; a sudden drop in `mode=grounded` share in
  traces is the signal to alert on.
- Rate limiter and cache are per-process, not shared across workers.
- Judge–human calibration (kappa) not measured; see `docs/eval_rubric.md`.
- No streaming endpoint or token budget yet.
