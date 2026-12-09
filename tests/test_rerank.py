
"""Reranking keeps the chunk objects and orders by cross-encoder score."""

import pytest

from src.rag.chunk import Chunk
from src.rag.rerank import rerank
from src.rag.retrieve import Hit


class StubReranker:
    def __init__(self, scores):
        self.scores = scores
        self.calls = []

    def score(self, query, texts):
        self.calls.append((query, texts))
        return self.scores


def hits():
    return [
        Hit(Chunk("d1:c0", "d1", 1, "", "alpha"), 0.9),
        Hit(Chunk("d2:c0", "d2", 1, "", "beta"), 0.8),
        Hit(Chunk("d3:c0", "d3", 1, "", "gamma"), 0.7),
    ]


def test_rerank_orders_by_the_cross_encoder_not_by_retrieval_score():
    result = rerank("q", hits(), StubReranker([0.1, 0.9, 0.5]), top_k=3)

    assert [hit.chunk.chunk_id for hit in result] == ["d2:c0", "d3:c0", "d1:c0"]


def test_rerank_respects_top_k():
    assert len(rerank("q", hits(), StubReranker([0.1, 0.9, 0.5]), top_k=2)) == 2


def test_rerank_rejects_a_score_count_mismatch():
    with pytest.raises(ValueError, match="different number"):
        rerank("q", hits(), StubReranker([0.1]))


def test_empty_hits_skip_the_model():
    stub = StubReranker([])

    assert rerank("q", [], stub) == []
    assert stub.calls == []
