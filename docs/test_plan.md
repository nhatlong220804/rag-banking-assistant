# Test plan

Run everything locally with `pytest` and `ruff check src tests scripts`; CI runs both, then
builds the synthetic corpus and runs the retrieval regression gate.

## Unit tests

| Area | File | What it locks down |
|---|---|---|
| Chunking | `tests/test_chunking.py` | boundaries, overlap, heading sections, invalid size |
| Retrieval | `tests/test_retrieval.py` | BM25 exact term, dense path, RRF, empty index, metrics |
| Routing | `tests/test_router.py` | ids/quotes to BM25, paraphrase to hybrid, doc-id extraction |
| Rerank | `tests/test_rerank.py` | ordering by cross-encoder score, top-k, mismatch |
| Answers | `tests/test_answer.py` | refusal on off-topic, citation, number sentence, empty index |
| Generation | `tests/test_generate.py` | citation guard, prompt injection as data, context budget, env client |
| Tools | `tests/test_tools.py` | narrow SQL allowlist, missing DB, router choice |
| Guardrails | `tests/test_guardrails.py` | injection patterns, PII masking, amounts untouched, rate window, length |
| Cache | `tests/test_cache.py` | normalization, LRU eviction, hit-rate stats, Tools wiring |
| Trace | `tests/test_trace.py` | JSONL record, summary p95/refusal/cost, cost estimation |
| Streaming | `tests/test_stream.py` | meta/token/done events, empty answer |
| Metrics / kappa | `tests/test_kappa.py` | chance-corrected agreement, bad input |

## Contract and security tests

- `tests/test_api.py`: `/chat` guardrails (injection, PII, 429), trace id + trace write,
  `/chat/stream` event sequence.
- `tests/test_resilience.py`: failing LLM falls back to extractive; missing fact DB returns 503.
- SQL surface: `count_facts` rejects any kind outside `amount`/`days` (no free-form SQL).

## Data tests and eval

- `scripts/build_corpus.py` writes 61 PDFs (60 templated + POL-999 injection) and a manifest.
  It needs a Unicode TTF font (Segoe UI/Arial on Windows, DejaVu on Linux; Docker and CI
  install `fonts-dejavu-core`) so Vietnamese diacritics survive extraction.
- `scripts/eval_retrieval.py`, `eval_answer.py`, `eval_grounded.py` write measured reports.
- `scripts/eval_heldout.py` writes `reports/heldout_split.md`: post-hoc 80/20 split, 96 dev /
  24 held-out answerable (recall@5 0.875 dev / 0.958 held-out, with the doc-id filter).
- Retrieval grading uses `src/rag/golden.py` `support_ids` (answer hint + doc match) so
  chunking configs are compared on text spans, not on config-specific chunk ids.
- `scripts/eval_ci.py --limit 30 --min-recall 0.80` is the CI gate on dev-split questions;
  baseline 0.8333.
- Golden set checks are in the scripts (answerable vs unanswerable split, support chunks).

## Load and chaos

- Load: `scripts/load_test.py` against a running server; report in `reports/load_test.md`
  (20 concurrent p95 73.9 ms, 50 concurrent p95 106.1 ms, 0 errors with the limiter raised).
- Chaos covered by tests: LLM failure fallback, missing SQLite fact DB (503), empty index
  refusal, oversized input (422), rate limit (429).

## Known gaps

- The dev/held-out split is post-hoc; tuning already used the full set, so held-out is only
  a sanity check. Grounded evaluation (reports/m3-grounded.md) is still overall only.
- Judge–human kappa needs 30 human labels; tooling exists (`scripts/kappa.py`,
  `docs/human_eval_template.csv`), labels are not collected.
- No UI or browser tests; the API is exercised by direct function calls with stubbed state so
  tests do not load the embedding model.
