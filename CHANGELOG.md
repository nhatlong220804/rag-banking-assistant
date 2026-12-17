# Changelog

## [0.7.0] - 2026-12-17

### Added

- Corpus v2: 60 unique products (5 bases x 12 tiers), one fee/limit/income/duration value per
  document, product metadata attached to pages/chunks from the manifest (ADR 007).
- Golden set v2: 150 questions = 120 answerable across six fact families (fee, limit, income,
  process, return, dispute; 10 named + 10 unnamed each) + 30 unanswerable; data tests lock the
  stratification (ADR 007).
- Product-name metadata filter: exact product names resolve to one document, same as `POL-xxx`
  ids (`router.product_doc_id`; ADR 008).
- 30-item human-eval sample `docs/human_eval.csv` and `scripts/make_human_eval.py` with a
  deterministic `rule_faithfulness` stand-in judge for kappa calibration (ADR 004/rubric).

### Changed

- Hybrid fusion uses per-query min-max normalisation with BM25 weight 0.6 / dense 0.4; unnamed
  MRR 0.755 (RRF60) -> 0.823 (ADR 008).
- Extractive answers quote the best-matching sentence with the requested unit; refusal adds
  an entity gate (known doc id or exact product) on top of overlap 0.3; header/footer cleaning
  now inspects only the first 2 and last 1 non-empty lines so repeated body paragraphs survive.
- Re-measured on golden v2: retrieval 1.000 named / 1.000 unnamed, MRR 0.8196
  (`routed-no-filter` 0.600 / 0.900, MRR 0.685); citation precision 0.975; refusal 1.000
  (n=30) with share answered 1.000; held-out recall 1.000 (MRR 0.811 dev / 0.850 held-out);
  load p95 586.2 ms (20 concurrent) / 411.4 ms (50); CI gate 1.0000 with floor 0.95.
- `reports/m3-grounded.md` and `reports/rewrite.md` are marked legacy corpus v1 until an LLM
  re-runs them on v2. 119 tests.

## [0.6.1] - 2026-12-17

### Added

- Document-id metadata filter: when a question names a document id, retrieval candidates are
  restricted to that document (`router.doc_id`, `HybridIndex.search(..., doc_id=...)`);
  extractive, grounded, rewrite and evaluation callers pass the filter. See ADR 006.

### Changed

- Re-ran measurements: named recall@5 0.810 -> 0.983, MRR 0.628 -> 0.701, extractive citation
  precision 0.525 -> 0.592, held-out recall 0.875 -> 0.958, CI gate 0.7667 -> 0.8333 with
  floor raised from 0.73 to 0.80. Reports, README, case study, model card, rubric and ADRs
  updated; grounded and rewrite reports still predate the filter (they need an LLM).

## [0.6.0] - 2026-12-17

First measured release of the banking-policy RAG assistant. Earlier tags `v0.1.0` to `v0.5.0`
are milestone snapshots from the build-up; `v0.6.0` is the tagged state that matches this
changelog.

### Added

- PDF ingestion, fixed-600/80 and heading-aware chunking, BM25 + multilingual dense retrieval
  with RRF, and id/quoted-phrase routing.
- Extractive answerer with page-level citations and lexical-overlap refusal.
- Optional grounded answerer using any OpenAI-compatible model, with a code-level citation
  guard and context/output token budgets.
- FastAPI `/chat`, `/chat/stream` (SSE), and `/health`.
- Guardrails: prompt-injection filter, PII redaction, 500-char input cap, configurable
  in-memory rate limiter.
- Normalized-query cache, JSONL traces with retrieval scores/latency/tokens/cost, and a trace
  summary script.
- 130-question golden set with 48 amount / 72 day / 10 unanswerable questions and a post-hoc
  dev/held-out split.
- Evaluation suite: retrieval ablation, citation/refusal, held-out split, 3-model embedding
  benchmark, multi-query/HyDE measurement, load test, and a CI regression gate.
- Design doc, five ADRs, eval rubric, model card, test plan, runbook, bug log, architecture,
  and case study.

### Changed

- Corpus PDFs are generated with a Unicode TTF font; Helvetica had replaced Vietnamese
  diacritics with `?`.
- Default chunking switched from heading-aware to fixed-600/80 after re-measurement on the
  clean-text corpus.
- Retrieval is graded by supporting text (`answer_hint` + document), not by chunk ids from a
  different chunking configuration.
- LLM failures fall back to the extractive answerer; missing fact DB returns 503.
- `Makefile` and `task.ps1` now build the corpus explicitly and match the scripts that exist.

### Known limitations

- Recall, MRR, citation precision, and extractive refusal remain below their targets.
- The held-out split is post-hoc; the judge is self-graded and kappa is not measured.
- Reranking is measured but off by default (~4 s/query on CPU).
- No authentication, document-level ACL, or multi-worker shared cache/rate limit.
