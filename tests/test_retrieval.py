"""Retrieval: exact terms, dense path, fusion, and empty inputs."""

import zlib

import numpy as np
import pytest

from src.rag.chunk import Chunk
from src.rag.metrics import citation_precision, mrr, recall_at_k
from src.rag.retrieve import HybridIndex, _minmax, tokenize


class StubEmbedder:
    """Deterministic bag-of-tokens vectors, so tests do not need a model download."""

    dimension = 64

    def embed(self, texts):
        vectors = []
        for text in texts:
            vector = np.zeros(self.dimension, dtype=np.float32)
            for token in tokenize(text):
                vector[zlib.crc32(token.encode()) % self.dimension] += 1.0
            vectors.append(vector)
        return vectors


def make_chunks() -> list[Chunk]:
    return [
        Chunk("d1:c0", "d1", 1, "Phí", "Phí thường niên của thẻ tín dụng là 200.000 đồng."),
        Chunk("d2:c0", "d2", 1, "Hạn mức", "Hạn mức tối đa là 50.000.000 đồng."),
        Chunk("d3:c0", "d3", 1, "Tranh chấp", "Khách hàng phải thông báo tranh chấp trong 7 ngày."),
    ]


def test_bm25_finds_the_chunk_with_the_exact_term():
    index = HybridIndex(make_chunks())

    hits = index.search("hạn mức tối đa", k=1, mode="bm25")

    assert hits[0].chunk.chunk_id == "d2:c0"


def test_hybrid_returns_at_most_k_hits():
    index = HybridIndex(make_chunks(), embedder=StubEmbedder())

    assert len(index.search("phí thường niên", k=2)) == 2


def test_hybrid_scores_are_finite():
    index = HybridIndex(make_chunks(), embedder=StubEmbedder())

    hits = index.search("tranh chấp 7 ngày", k=3)

    assert all(np.isfinite(hit.score) for hit in hits)


def test_dense_mode_uses_the_embedder():
    index = HybridIndex(make_chunks(), embedder=StubEmbedder())

    hits = index.search("hạn mức", k=3, mode="dense")

    assert {hit.chunk.chunk_id for hit in hits}


def test_search_filters_to_the_named_document():
    index = HybridIndex(make_chunks(), embedder=StubEmbedder())

    hits = index.search("hạn mức tối đa", k=5, mode="hybrid", doc_id="d2")

    assert [hit.chunk.chunk_id for hit in hits] == ["d2:c0"]


def test_unknown_document_filter_returns_no_hits():
    assert HybridIndex(make_chunks()).search("hạn mức", mode="bm25", doc_id="nope") == []


def test_minmax_scales_scores_to_the_unit_range():
    scores = np.array([2.0, 4.0, 6.0], dtype=np.float32)

    assert np.allclose(_minmax(scores), [0.0, 0.5, 1.0])


def test_minmax_handles_constant_scores():
    scores = np.array([3.0, 3.0], dtype=np.float32)

    assert np.allclose(_minmax(scores), [0.0, 0.0])


def test_empty_index_returns_no_hits():
    assert HybridIndex([]).search("anything") == []


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError, match="bm25"):
        HybridIndex(make_chunks()).search("x", mode="magic")


def test_recall_at_k_counts_a_gold_hit_inside_the_window():
    assert recall_at_k(["a", "b", "c"], ["c"], k=3) == 1.0
    assert recall_at_k(["a", "b", "c"], ["c"], k=2) == 0.0


def test_mrr_rewards_earlier_hits():
    assert mrr(["a", "b", "c"], ["a"]) == 1.0
    assert mrr(["a", "b", "c"], ["c"]) == pytest.approx(1 / 3)
    assert mrr(["a"], ["z"]) == 0.0


def test_citation_precision_ignores_uncited_support():
    assert citation_precision(["a", "b"], ["a"]) == pytest.approx(0.5)
    assert citation_precision([], ["a"]) == 0.0
