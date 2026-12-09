"""Rerank retrieved candidates with a cross-encoder.

Retrieval is cheap and recall-oriented; a cross-encoder reads the pair and is far
better at ordering, which is what citation precision depends on.
"""

from __future__ import annotations

from typing import Protocol

from src.rag.retrieve import Hit


class Reranker(Protocol):
    def score(self, query: str, texts: list[str]) -> list[float]: ...


class FastEmbedReranker:
    def __init__(self, model_name: str = "jinaai/jina-reranker-v2-base-multilingual") -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self.model = TextCrossEncoder(model_name=model_name)

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        return [float(value) for value in self.model.rerank(query, texts)]


def rerank(query: str, hits: list[Hit], reranker: Reranker, top_k: int = 5) -> list[Hit]:
    """Return the best `top_k` hits by cross-encoder score, keeping the chunk objects."""
    if not hits:
        return []
    scores = reranker.score(query, [hit.chunk.text for hit in hits])
    if len(scores) != len(hits):
        raise ValueError("reranker returned a different number of scores than texts")
    order = sorted(range(len(hits)), key=lambda index: scores[index], reverse=True)[:top_k]
    return [Hit(hits[index].chunk, scores[index]) for index in order]
