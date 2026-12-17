# Test plan

Run everything locally with `pytest` and `ruff check src tests scripts`; CI runs both, then
builds the synthetic corpus, regenerates the golden set, and runs the retrieval regression
gate.

## Unit tests

| Area | File | What it locks down |
|---|---|---|
| Chunking / ingestion | `tests/test_chunking.py` | boundaries, overlap, heading sections, invalid size, repeated header/footer cleaning keeps repeated body paragraphs, product metadata propagation |
| Retrieval | `tests/test_retrieval.py` | BM25 exact term, dense path, min-max normalisation, empty index, metrics, doc filter |
| Routing | `tests/test_router.py` | ids/quotes to BM25, paraphrase to hybrid, doc-id extraction, product-name-to-document matching |
| Rerank | `tests/test_rerank.py` | ordering by cross-encoder score, top-k, mismatch |
| Answers | `tests/test_answer.py` | refusal on off-topic / no entity, citation, domain sentence, unit-aware sentence choice, product filter, empty index |
| Generation | `tests/test_generate.py` | citation guard, prompt injection as data, context budget, env client, doc filter |
| Tools | `tests/test_tools.py` | narrow SQL allowlist, missing DB, router choice |
| Guardrails | `tests/test_guardrails.py` | injection patterns, PII masking, amounts untouched, rate window, length |
| Cache | `tests/test_cache.py` | normalization, LRU eviction, hit-rate stats, Tools wiring |
| Trace | `tests/test_trace.py` | JSONL record, summary p95/refusal/cost, cost estimation |
| Streaming | `tests/test_stream.py` | meta/token/done events, empty answer |
| Metrics / kappa | `tests/test_kappa.py` | chance-corrected agreement, bad input |
| Golden grading / data | `tests/test_golden.py`, `tests/test_golden_data.py` | document + family cue + whole-fact value matching; 150-question balance, no duplicate questions, evidence fields |
| Human-eval helper | `tests/test_human_eval.py` | rule-based faithfulness scores 5 / 3 / 1 |

## Contract and security tests

- `tests/test_api.py`: `/chat` guardrails (injection, PII, 429), trace id + trace write,
  `/chat/stream` event sequence.
- `tests/test_resilience.py`: failing LLM falls back to extractive; missing fact DB returns 503.
- SQL surface: `count_facts` rejects any kind outside `amount`/`days` (no free-form SQL).

## Data tests and eval

- `scripts/build_corpus.py` writes 61 PDFs (60 templated with unique products and one value per
  fact family + POL-999 injection) and a manifest. It needs a Unicode TTF font (Segoe UI/Arial
  on Windows, DejaVu on Linux; Docker and CI install `fonts-dejavu-core`) so Vietnamese
  diacritics survive extraction and body paragraphs are not removed as furniture.
- `scripts/build_eval.py` writes the 150-question golden v2 set: six families x 20 (10 named,
  10 unnamed), 30 unanswerable, post-hoc 80/20 split.
- `scripts/eval_retrieval.py` writes `reports/m1-retrieval.md`: fixed-600/80 routed + filter is
  1.000 named / 1.000 unnamed, MRR 0.8196; routed-no-filter ablation 0.600 / 0.900, MRR 0.685.
- `scripts/eval_answer.py` writes `reports/m2-answer.md`: citation 0.975, refusal 1.000,
  share answered 1.000.
- `scripts/eval_heldout.py` writes `reports/heldout_split.md`: 93 dev / 27 held-out answerable
  (recall 1.000 both; MRR 0.811 vs 0.850).
- `scripts/eval_embeddings.py` writes `reports/embedding_benchmark.md`: all three models tie
  at 1.000 recall; MiniLM MRR 0.8196, potion 0.8036, mpnet 0.8112.
- `scripts/eval_ci.py --limit 30 --min-recall 0.95` is the CI gate on dev-split questions;
  baseline 1.0000.
- `scripts/make_human_eval.py` writes 30 stratified samples to `docs/human_eval.csv` with
  `human_score` blank; `scripts/kappa.py` computes agreement once a person fills the column.
- `scripts/eval_grounded.py` and `eval_rewrite.py` need an LLM; their reports are legacy
  corpus-v1 measurements.

## Load and chaos

- Load: `scripts/load_test.py` against a running server with `RATE_LIMIT` raised; report in
  `reports/load_test.md` (20 concurrent p95 586.2 ms, 50 concurrent p95 411.4 ms, 0 errors).
- Chaos covered by tests: LLM failure fallback, missing SQLite fact DB (503), empty index
  refusal, oversized input (422), rate limit (429).

## Known gaps

- The dev/held-out split is post-hoc; tuning used the full set, so held-out is only a sanity
  check. Grounded evaluation still needs an LLM re-run on corpus v2.
- Judge–human kappa needs 30 human labels: `docs/human_eval.csv` is prepared with a rule-based
  stand-in judge; fill `human_score` and run `scripts/kappa.py`.
- No UI or browser tests; the API is exercised by direct function calls with stubbed state so
  tests do not load the embedding model.
