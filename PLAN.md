# P2 — Production RAG + Agent (Banking Policy Assistant)

> **Status (2026-12-17):** executed through milestone m22 (v0.7.0). Measured results, decisions, and
> where the plan diverged from reality are in [README.md](README.md),
> [docs/case_study.md](docs/case_study.md), and
> [docs/design/001-ingestion-retrieval.md](docs/design/001-ingestion-retrieval.md#10-spec-vs-reality).
> The checkboxes below are the original plan and are not kept in sync.

**Repo:** `rag-banking-assistant`
**Vai trò:** AI/LLM Engineer (solo, production-style)
**Nối tiếp:** dùng lại `mcp-sql-agent` đã có làm nền, không viết lại từ đầu.

---

## 1. Project charter

### Vision
Trợ lý nội bộ trả lời câu hỏi về **chính sách ngân hàng/insurance** với:
- câu trả lời **có citation page-level**;
- **từ chối** khi không đủ bằng chứng (không bịa);
- agent gọi được **2 tool**: `search_policy` (RAG) và `query_sql` (read-only).

### Người dùng
- Nhân viên CSKH / vận hành tra chính sách nhanh.
- Risk/compliance cần dẫn nguồn để kiểm chứng.

### Non-goals
- Không fine-tune LLM (chỉ dùng API + RAG).
- Không xây UI phức tạp (Streamlit/Gradio là đủ demo).
- Không xử lý mọi loại giấy tờ scan kém chất lượng; nêu rõ giới hạn.
- Không hứa "chat với mọi tài liệu"; scope = bộ PDF chính sách đã ingest.

### Success metrics (target, điền số thật sau khi đo)
| Metric | Target |
|---|---|
| Retrieval recall@5 | ≥ 0.85 |
| MRR | ≥ 0.75 |
| Citation precision | ≥ 0.90 |
| Faithfulness (judge) | ≥ 0.85 |
| Refusal accuracy (unanswerable) | ≥ 0.80 |
| Judge–human Cohen's kappa | ≥ 0.60 |
| p95 latency | ≤ 3s (không stream), ≤ 1.5s first token (stream) |
| Cost/query | ≤ $0.01 |

---

## 2. Tư duy thiết kế

### First principles
- RAG là bài toán **retrieval trước, generation sau**. Generation hỏng 80% là do retrieve sai, không phải do prompt.
- Câu trả lời chỉ đáng tin nếu **truy vết được về chunk nguồn**. Citation là sản phẩm, không phải phụ lục.
- "Không biết" là một câu trả lời đúng. Hệ thống không có refusal = hệ thống bịa.
- Agent không phải chatbot: agent phải **chọn tool**, **kiểm tra kết quả**, **dừng khi đủ**.

### Inversion — làm sao để project fail?
- Chunk cắt giữa bảng → mất ngữ cảnh → trả lời sai mà citation vẫn "đúng trang".
- Chỉ dùng dense retrieval → fail câu hỏi số hiệu điều khoản, mã sản phẩm (exact match).
- Golden set do chính mình nghĩ ra theo kiểu "dễ" → metric đẹp, production fail.
- LLM judge không calibrate → điểm faithfulness vô nghĩa.
- Không chặn prompt injection trong PDF → tài liệu độc có thể điều khiển model.
- Không có eval regression trong CI → đổi prompt/chunk làm giảm chất lượng âm thầm.

### MECE
- **Ingestion**: parse, OCR, bảng, header/footer, version tài liệu, metadata.
- **Index**: chunking, embedding, hybrid index, metadata filter.
- **Retrieval**: BM25 + dense + fusion + rerank + query rewrite.
- **Generation**: prompt, citation, refusal, streaming.
- **Evaluation**: golden set, retrieval metrics, answer metrics, judge calibration.
- **Agent**: tool schema, routing, multi-step, error handling, budget.
- **Ops**: tracing, cost, cache, guardrails, load, CI eval gate.

### Pre-mortem (6 tháng sau bị bỏ)
- Không ai tin câu trả lời vì citation sai trang.
- Không đo được cải thiện khi đổi chunk/embedding.
- Agent gọi tool vô hạn → tốn tiền.
- Không có test → refactor prompt làm hỏng toàn bộ.
→ Mỗi rủi ro phải có artifact: citation verifier, eval harness, budget guard, eval CI.

### Constraints
- Solo, ~5h/ngày.
- Ngân sách LLM API nhỏ: dùng model rẻ cho eval hàng loạt, model mạnh chỉ để spot-check.
- Tiếng Việt là ngôn ngữ chính → embedding/reranker phải chọn có hỗ trợ tiếng Việt.
- Không có GPU → không fine-tune; nếu L4 thì dùng API hoặc model nhỏ chạy CPU.

---

## 3. Architecture

```
                ┌──────────────────────────────────────────┐
PDF corpus ──►  │ Ingestion                                │
(100–300)       │  parse → OCR fallback → table extract     │
                │  → clean header/footer → metadata         │
                │  → chunk (heading-aware) → dedupe/version │
                └───────────────┬──────────────────────────┘
                                │
                ┌───────────────▼──────────────────────────┐
                │ Index                                    │
                │  Qdrant (dense) + BM25 (sparse)          │
                │  metadata: doc_id, page, section, version│
                └───────────────┬──────────────────────────┘
                                │
User ──► FastAPI /chat ──► Agent router ──┬─► search_policy(query, filters)
                                          │      hybrid → RRF → rerank → top-k
                                          └─► query_sql(read-only, allowlist)
                                                 │
                                ┌────────────────▼─────────────────┐
                                │ Generation                        │
                                │  prompt + context + citation IDs  │
                                │  refusal nếu evidence yếu         │
                                │  citation verifier (chunk ↔ claim)│
                                └────────────────┬─────────────────┘
                                                 │
              ┌──────────────────────────────────▼──────────────────┐
              │ Observability: trace (retrieval scores, tokens, cost)│
              │ Guardrails: PII, prompt-injection, rate limit        │
              └─────────────────────────────────────────────────────┘
```

### Thành phần code
```
src/
  ingest/
    parse.py          # PDF → text + tables, OCR fallback
    clean.py          # header/footer, hyphenation, unicode
    chunk.py          # heading-aware, size/overlap config
    index.py          # embed + upsert Qdrant + BM25
  retrieve/
    hybrid.py         # BM25 + dense + RRF
    rerank.py         # cross-encoder / LLM rerank
    rewrite.py        # multi-query, HyDE
  generate/
    prompt.py
    answer.py         # citation + refusal
    verify.py         # citation precision check
  agent/
    tools.py          # search_policy, query_sql
    router.py         # tool selection, budget, stop condition
  eval/
    golden.py         # load golden set
    retrieval_metrics.py
    answer_metrics.py
    judge.py          # LLM judge + calibration
  api/
    main.py           # FastAPI /chat, /search, /health
  guardrails/
    injection.py
    pii.py
```

---

## 4. Data

### Corpus
- 100–300 PDF chính sách công khai (ngân hàng, bảo hiểm, fintech) + một phần synthetic có kiểm soát.
- Cần đa dạng: có bảng, có header/footer, có scan, có nhiều version.
- Lưu `data/manifest.json`: doc_id, title, version, effective_date, page_count, source_url, license.

### Golden set (150 câu)
Phân tầng bắt buộc:
| Loại | Số câu | Mục đích |
|---|---|---|
| Factoid 1-hop | 50 | recall cơ bản |
| So sánh / multi-hop | 25 | tổng hợp 2+ chunk |
| Số liệu / bảng | 25 | parse bảng |
| Điều khoản cụ thể (exact term) | 20 | kiểm tra BM25 |
| Không trả lời được | 30 | refusal calibration |

Mỗi item: `question`, `answer_gold`, `evidence: [{doc_id, page, chunk_id}]`, `type`, `difficulty`.

### Quy tắc vàng
- Golden set viết **trước** khi tối ưu retrieval, để tránh overfit.
- 20% golden set giữ làm **held-out**, không dùng trong lúc tune.
- Không để câu hỏi nào lấy nguyên văn câu trong tài liệu (tránh test copy-paste).

---

## 5. Execution

### M1 — Ingestion, parsing quality, chunking ablation, embedding benchmark

**Tasks**

**Trước khi code:** viết draft `docs/design/001-ingestion-retrieval.md` — chunk contract, metadata schema, citation schema, refusal policy, failure modes. Không ingest trước khi mục 5.2 (interface) và 5.4 (failure modes) xong.

1. Tải corpus, tạo manifest, thống kê: số trang, loại file, có scan không.
2. `parse.py`: `pymupdf` cho text, `pdfplumber` cho bảng, OCR fallback (`tesseract` hoặc `paddleocr`) khi text density thấp.
3. `clean.py`: bỏ header/footer lặp, nối hyphen, chuẩn hóa unicode, bỏ mục lục.
4. Đo **parsing quality** trên 20 trang mẫu gán nhãn tay: % text đúng, % bảng đúng.
5. `chunk.py` với 3 chiến lược:
   - fixed 512/overlap 64;
   - heading-aware (theo mục);
   - semantic (theo embedding similarity breakpoint).
6. Grid: size ∈ {256, 512, 1024}, overlap ∈ {0, 64, 128} → đo recall@5 sơ bộ trên 30 câu.
7. Embedding benchmark 3 model (multilingual/Vietnamese-friendly): recall@5, latency, cost/1k chunk.
8. Ghi `reports/chunking_ablation.md`, `reports/embedding_benchmark.md`.

**Acceptance**
- `make ingest` chạy từ corpus → Qdrant có index.
- Bảng ablation chunking + embedding có số.
- Quyết định chunk size/embedding có lý do, ghi ADR `docs/adr/001-chunking.md`.

### M2 — Hybrid retrieval, rerank, query rewriting

**Tasks**
1. `hybrid.py`: BM25 (rank_bm25 hoặc OpenSearch) + dense, fusion RRF; tham số `k` và weight.
2. Metadata filter: theo `doc_id`, `effective_date`, `doc_type`.
3. Ablation retrieval: dense-only vs BM25-only vs hybrid vs hybrid+rerank.
4. `rerank.py`: cross-encoder multilingual; đo delta recall@5/MRR và latency.
5. `rewrite.py`: multi-query (3 biến thể) và HyDE; đo delta, đo cost tăng.
6. Query routing: câu hỏi có số hiệu điều khoản → boost BM25; câu hỏi ngữ nghĩa → boost dense.
7. Ghi `reports/retrieval_ablation.md` với bảng: method, recall@5, MRR, p95 latency, cost.

**Acceptance**
- Bảng ablation đầy đủ, có kết luận "dùng gì và vì sao".
- Held-out 20% không dùng trong mốc này.

### M3 — Generation, citation, refusal, judge calibration

**Tasks**
1. `answer.py`: prompt yêu cầu trả lời **chỉ từ context**, trả JSON `{answer, citations: [{doc_id, page, chunk_id}], confidence}`.
2. **Citation verifier**: với mỗi claim, kiểm tra chunk được cite có thực sự chứa evidence (NLI model hoặc LLM judge nhỏ) → citation precision.
3. **Refusal**: ngưỡng theo retrieval score + verifier; test 30 câu unanswerable → refusal accuracy, false-refusal rate trên câu trả lời được.
4. Golden set đầy đủ 150 câu; chạy end-to-end, lưu kết quả.
5. **LLM judge**: rubric faithfulness/relevance 1–5; calibrate bằng 30 cặp judge-vs-human, tính Cohen's kappa; nếu kappa < 0.6 thì sửa rubric, không tin điểm judge.
6. Adversarial: prompt injection nhúng trong PDF, PII trong câu hỏi, câu multi-hop, câu mơ hồ.
7. Ghi `reports/answer_eval.md`, `reports/judge_calibration.md`.

**Acceptance**
- Citation precision và refusal accuracy có số.
- Kappa được báo cáo; nếu thấp, ghi rõ giới hạn.
- Prompt injection test có kết quả pass/fail.

### M4 — Agent, guardrails, tracing, load, deploy, docs

**Tasks**
**Spec:** điền mục **"Spec vs reality"** trong design doc; viết 4 ADR: chunking, embedding model, hybrid + rerank, refusal policy.
1. `tools.py`: `search_policy(query, filters)` và `query_sql(sql)` read-only (allowlist bảng, timeout, LIMIT bắt buộc).
2. `router.py`: chọn tool, tối đa N bước, budget token/tiền, dừng khi đủ evidence; log từng bước.
3. Guardrails: injection filter, PII redaction, rate limit, max input length.
4. Tracing: mỗi request lưu retrieval scores, tool calls, token in/out, cost, latency → JSON log + bảng tổng hợp.
5. Cache: cache retrieval theo query normalized; đo hit rate và tiết kiệm.
6. Load test: 20–50 concurrent, đo p95, error rate.
7. Docker + docker-compose (API + Qdrant); deploy demo (Render/Fly/Azure Container Apps).
8. README + architecture + ADR + runbook; demo video 60–90s.
9. Tag `v0.1.0`.

**Acceptance**
- `docker compose up` chạy, `/chat` trả citation thật.
- Trace có đủ retrieval score + cost.
- Load report có p95/error rate.
- CI chạy eval regression trên golden set nhỏ (30 câu) và fail nếu metric tụt quá ngưỡng.

---

## 6. Depth checklist

### L1 Core
- [ ] Ingest PDF → chunk → index.
- [ ] Hybrid retrieval + generation có citation.
- [ ] FastAPI + Docker.

### L2 Rigor
- [ ] Parsing quality đo trên mẫu gán nhãn.
- [ ] Chunking ablation (3 chiến lược × grid size/overlap).
- [ ] Embedding benchmark 3 model (recall, latency, cost).
- [ ] Hybrid + RRF + tune weight.
- [ ] Query rewriting (multi-query, HyDE) có đo delta.
- [ ] Reranker cross-encoder vs LLM, đo delta + latency.
- [ ] Citation verification → citation precision.
- [ ] Refusal calibration (ngưỡng, false refusal).
- [ ] Golden set 150 phân tầng, có held-out.
- [ ] Judge calibration, Cohen's kappa.
- [ ] Adversarial: injection, PII, multi-hop, unanswerable.
- [ ] Access control theo tài liệu (metadata filter).

### L3 Production
- [ ] Streaming + token budget + cost/query.
- [ ] Tracing đầy đủ (retrieval score, tool, token, latency).
- [ ] Cache + đo hit rate.
- [ ] Load test concurrent, p95.
- [ ] Eval regression trong CI với ngưỡng fail.
- [ ] Guardrails: PII, injection, rate limit.
- [ ] Runbook + alert.

### L4 chọn 1
- [ ] Reproduce HyDE/Self-RAG/RRF + ablation sạch.
- [ ] Fine-tune Vietnamese embedding/reranker (nếu có data).
- [ ] Nghiên cứu calibration của LLM judge (agreement theo loại câu hỏi).

---

## 7. Metrics & cách đo

| Metric | Công thức / cách đo | Ghi chú |
|---|---|---|
| Recall@5 | % câu có ≥1 evidence chunk trong top-5 | đo trên golden set |
| MRR | mean 1/rank của chunk đúng đầu tiên | |
| Citation precision | % claim có citation thực sự support | verifier + spot-check tay 30 mẫu |
| Faithfulness | judge rubric 1–5, chuẩn hóa 0–1 | chỉ tin nếu kappa ≥ 0.6 |
| Refusal accuracy | % câu unanswerable bị từ chối đúng | kèm false refusal |
| p95 latency | đo 100 request | tách retrieval vs generation |
| Cost/query | token in/out × giá | log theo request |
| Cache hit rate | hits / total | |

---

## 8. QA / test plan

- **Unit**: chunk boundaries, RRF fusion, citation extractor, SQL allowlist, prompt builder.
- **Data tests**: manifest đủ field, không trùng doc_id, page number hợp lệ, encoding UTF-8.
- **Retrieval regression**: golden set 30 câu trong CI, fail nếu recall@5 giảm > 3 điểm.
- **Contract**: `/chat` response schema (answer, citations, confidence, trace_id).
- **Security**: injection payload, PII payload, SQL injection, oversized input.
- **Load**: Locust/k6 20–50 concurrent.
- **Chaos**: Qdrant down, LLM API timeout, rate limit → fallback + không 500.
- **Human eval**: 30 mẫu chấm tay, lưu `docs/human_eval.csv`.

Artifacts: `docs/test_plan.md`, `docs/bug_log.md`, `docs/runbook.md`, `docs/model_card.md` (cho LLM pipeline).

---

## 9. GitHub / CI/CD

### Repo tree
```
rag-banking-assistant/
  README.md
  Makefile
  pyproject.toml
  Dockerfile
  docker-compose.yml
  src/
  tests/
  eval/
    golden_set.jsonl
    run_eval.py
  data/
    manifest.json          # không commit PDF
  docs/
    adr/
    architecture.png
    runbook.md
  reports/
    chunking_ablation.md
    retrieval_ablation.md
    answer_eval.md
    load_test.md
  .github/workflows/ci.yml
```

### CI
- ruff + pytest.
- `make eval-ci` trên 30 câu golden (dùng mock/cheap model nếu cần) → artifact metrics.
- docker build.
- Không chạy full 150 câu mỗi PR (tốn tiền); chạy nightly hoặc label `eval-full`.

### Secrets
- `OPENAI_API_KEY` / `AZURE_OPENAI_KEY` trong GitHub Secrets, không commit.
- Corpus PDF: tải bằng `scripts/download_corpus.py` hoặc GitHub Release.

---

## 10. Risks / pre-mortem

| Rủi ro | Cách tránh |
|---|---|
| Parse PDF hỏng | Đo parsing quality trước khi chunk; OCR fallback; loại tài liệu quá xấu và ghi rõ |
| Chunk cắt bảng | Heading-aware + table-aware chunk; giữ caption bảng |
| Metric đẹp giả | Golden set viết trước, có held-out, có câu khó |
| Judge thiên vị | Calibrate với human, báo kappa, không dùng judge làm ground truth tuyệt đối |
| Agent loop vô hạn | Max steps + budget token/tiền + stop condition |
| Prompt injection | Tách context khỏi instruction, filter, test adversarial |
| Chi phí eval | Model rẻ cho eval, cache, chạy nightly |
| Scope creep | Timebox theo mốc; bỏ L4 nếu trễ |

---

## 11. Superpowers workflow

- `brainstorming`: chốt corpus, loại câu hỏi, non-goals trước khi ingest.
- `writing-plans`: plan này → task 1–2h trong `docs/superpowers/plans/`.
- `test-driven-development`: mỗi module retrieval/eval có test trước.
- `systematic-debugging`: metric tụt → tìm tầng (parse/chunk/retrieve/generate), không sửa prompt mò.
- `requesting-code-review`: review trước merge, đặc biệt prompt + guardrails.
- `verification-before-completion`: chạy eval + demo trước khi báo xong.
- `finishing-a-development-branch`: merge, tag `v0.1.0`.

---

## 12. Spec track — lợi thế IS (bắt buộc)

Chi tiết + checklist: `projects/SPEC_TRACK.md`.

| Artifact | Đường dẫn | Viết khi | Xong khi |
|---|---|---|---|
| Design doc | `docs/design/001-ingestion-retrieval.md` | M1 (draft) | có chunk contract, metadata schema, citation schema, refusal policy, failure modes |
| Spec vs reality | cùng file, mục 10 | M4 | mỗi dòng có "spec said / reality / change / ADR" |
| ADR 001 | `docs/adr/001-chunking.md` | M1 | có bảng ablation làm bằng chứng |
| ADR 002 | `docs/adr/002-embedding-model.md` | M1 | recall@5 + latency + cost của 3 model |
| ADR 003 | `docs/adr/003-hybrid-rerank.md` | M2 | delta recall/MRR + delta latency |
| ADR 004 | `docs/adr/004-refusal-policy.md` | M3 | ngưỡng + false refusal rate |
| Eval rubric | `docs/eval_rubric.md` | M3 | tiêu chí chấm + ví dụ pass/fail |
| Runbook | `docs/runbook.md` | M4 | Qdrant down, LLM timeout, rate limit |

Điểm khác biệt của P2: **prompt/spec versioning** — mỗi thay đổi prompt hoặc retrieval
phải kèm một dòng trong `reports/` nói metric đổi bao nhiêu. Không có số thì không merge.

---

## 13. CV / interview

### CV bullets (điền số thật)
```
Production RAG Assistant for Banking Policies — Python, Qdrant, FastAPI, Docker
- Built ingestion + hybrid retrieval (BM25 + Vietnamese embeddings + rerank) over
  200+ policy PDFs with page-level citations.
- Created a 150-question stratified golden set; recall@5 0.xx, MRR 0.xx,
  citation precision 0.xx; improved over dense-only by xx%.
- Calibrated refusal on 30 unanswerable questions; LLM-judge vs human kappa 0.xx.
- Added tracing (latency, token cost), prompt-injection/PII guardrails; p95 xx ms
  at xx concurrent; cost $0.0xx/query.
- Extended the MCP SQL agent with read-only SQL + document tools and a step budget.
```

### Câu hỏi phỏng vấn
- Vì sao hybrid? Dense kém ở đâu?
- Chunk size/overlap ảnh hưởng gì? Đo bằng gì?
- Rerank cải thiện bao nhiêu, tốn bao nhiêu ms?
- Làm sao đánh giá faithfulness? Kappa là gì, vì sao cần?
- Prompt injection trong PDF xử lý thế nào?
- Khi nào fine-tune thay vì RAG?
- Agent biết dừng khi nào? Budget ra sao?
- Citation sai trang thì phát hiện thế nào?

---

## 14. Definition of Done

- [ ] `make ingest && make serve` chạy từ repo sạch.
- [ ] Demo trả lời 5 câu mẫu có citation đúng trang.
- [ ] 150 câu golden có kết quả, held-out được báo cáo riêng.
- [ ] Báo cáo ablation chunking + retrieval + rerank.
- [ ] Kappa judge–human được báo cáo.
- [ ] Adversarial test có kết quả.
- [ ] Load test + trace + cost/query.
- [ ] CI xanh, eval regression gate hoạt động.
- [ ] README 30 giây hiểu, có ảnh architecture + GIF demo.
- [ ] Tag `v0.1.0` + release notes.
- [ ] Design doc có mục "Spec vs reality"; 4 ADR accepted; eval rubric có ví dụ pass/fail.
