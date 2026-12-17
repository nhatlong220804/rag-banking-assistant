"""Query rewriting: multi-query variants and HyDE, then fuse the retrieved lists.

Both rewriters cost one extra LLM call per question. The fused list uses RRF so a hit
found by several variants outranks a hit found by one. The original query is always
included, so a bad rewrite cannot make retrieval worse for the exact query.
"""

from __future__ import annotations

from src.rag.llm import LLM
from src.rag.retrieve import Hit, HybridIndex
from src.rag.router import doc_id, product_doc_id, route

MULTI_QUERY_SYSTEM = """Viết lại câu hỏi của nhân viên ngân hàng thành 3 biến thể tìm kiếm
ngắn gọn bằng tiếng Việt, giữ nguyên số hiệu tài liệu và con số nếu có.
Mỗi biến thể trên một dòng, không đánh số, không giải thích."""

HYDE_SYSTEM = """Viết một đoạn văn 2-3 câu trả lời câu hỏi như thể trích từ một tài liệu
chính sách ngân hàng. Không thêm lời dẫn, chỉ trả về đoạn văn."""


def multi_query(llm: LLM, query: str, n: int = 3) -> list[str]:
    reply = llm.complete(MULTI_QUERY_SYSTEM, query)
    variants = []
    for line in reply.splitlines():
        cleaned = line.strip().lstrip("-*0123456789. )").strip()
        if cleaned and cleaned != query and cleaned not in variants:
            variants.append(cleaned)
    return [query, *variants[:n]]


def hyde(llm: LLM, query: str) -> str:
    reply = llm.complete(HYDE_SYSTEM, query).strip()
    return reply or query


def fuse(hit_lists: list[list[Hit]], top_k: int = 5, rrf_k: int = 60) -> list[Hit]:
    scores: dict[str, float] = {}
    chunks = {}
    for hits in hit_lists:
        for rank, hit in enumerate(hits):
            chunk_id = hit.chunk.chunk_id
            chunks.setdefault(chunk_id, hit.chunk)
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (rrf_k + rank + 1)
    ordered = sorted(scores, key=lambda chunk_id: scores[chunk_id], reverse=True)[:top_k]
    return [Hit(chunks[chunk_id], scores[chunk_id]) for chunk_id in ordered]


def rewrite_and_search(
    index: HybridIndex,
    query: str,
    llm: LLM,
    mode: str,
    k: int = 5,
    top_k: int = 5,
) -> list[Hit]:
    if mode == "multi-query":
        queries = multi_query(llm, query)
    elif mode == "hyde":
        queries = [query, hyde(llm, query)]
    else:
        raise ValueError("mode must be multi-query or hyde")

    target = doc_id(query) or product_doc_id(query, index.products)
    hit_lists = [
        index.search(item, k=k, mode=route(item), doc_id=target) for item in queries
    ]
    return fuse(hit_lists, top_k=top_k)
