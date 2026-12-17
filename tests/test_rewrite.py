
"""Query rewriting: variant parsing, HyDE fallback, and RRF fusion."""

import pytest

from src.rag.chunk import Chunk
from src.rag.llm import StubLLM
from src.rag.retrieve import Hit, HybridIndex
from src.rag.rewrite import fuse, hyde, multi_query, rewrite_and_search


def test_multi_query_keeps_the_original_and_parses_lines():
    llm = StubLLM(reply="1. phí thẻ tín dụng\n- hạn mức thẻ tín dụng\nphí thường niên")

    variants = multi_query(llm, "phí thẻ tín dụng là bao nhiêu")

    assert variants[0] == "phí thẻ tín dụng là bao nhiêu"
    assert "phí thẻ tín dụng" in variants
    assert "phí thường niên" in variants
    assert all(not variant.startswith("1.") for variant in variants)


def test_multi_query_deduplicates_variants():
    llm = StubLLM(reply="phí thẻ\nphí thẻ\n")

    assert multi_query(llm, "phí thẻ") == ["phí thẻ"]


def test_hyde_returns_the_generated_paragraph():
    llm = StubLLM(reply="Phí thường niên của thẻ tín dụng là 200.000 đồng.")

    assert hyde(llm, "phí thường niên") == "Phí thường niên của thẻ tín dụng là 200.000 đồng."


def test_hyde_falls_back_to_the_query_when_the_model_is_empty():
    assert hyde(StubLLM(reply="   "), "phí thường niên") == "phí thường niên"


def test_fuse_rewards_a_chunk_found_by_several_lists():
    a = Hit(Chunk("a", "a", 1, "", "alpha"), 0.9)
    b = Hit(Chunk("b", "b", 1, "", "beta"), 0.8)
    c = Hit(Chunk("c", "c", 1, "", "gamma"), 0.7)

    fused = fuse([[a, b], [b, c]], top_k=3)

    assert [hit.chunk.chunk_id for hit in fused] == ["b", "a", "c"]


def test_rewrite_and_search_keeps_the_original_query_in_the_lists():
    chunks = [
        Chunk("d1:c0", "d1", 1, "Phí", "Phí thường niên thẻ tín dụng là 200.000 đồng."),
        Chunk("d2:c0", "d2", 1, "Hạn mức", "Hạn mức tối đa là 50.000.000 đồng."),
        Chunk("d3:c0", "d3", 1, "Khác", "Nội dung khác không liên quan."),
    ]
    index = HybridIndex(chunks)
    llm = StubLLM(reply="phí thường niên\nhạn mức thẻ tín dụng\n")

    hits = rewrite_and_search(index, "phí thường niên thẻ tín dụng", llm, "multi-query")

    assert hits
    assert hits[0].chunk.chunk_id == "d1:c0"


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError, match="multi-query"):
        rewrite_and_search(HybridIndex([]), "q", StubLLM(), "magic")
