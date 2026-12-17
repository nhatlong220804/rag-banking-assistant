
"""Answering: refusal, citations, sentence choice."""

from src.rag.answer import ExtractiveAnswerer
from src.rag.chunk import Chunk
from src.rag.retrieve import HybridIndex


def index_with(text: str) -> HybridIndex:
    chunk = Chunk("DOC:p1:c0", "DOC", 1, "Phí", text)
    return HybridIndex([chunk])


def test_an_off_topic_question_is_refused():
    index = index_with("Phí thường niên của thẻ tín dụng là 200.000 đồng.")

    result = ExtractiveAnswerer(index).answer("lãi suất ở nước ngoài là bao nhiêu")

    assert result.refused is True
    assert result.citations == []


def test_a_matching_question_returns_a_citation():
    index = index_with("Phí thường niên của thẻ tín dụng là 200.000 đồng.")

    result = ExtractiveAnswerer(index, min_overlap=0.1).answer("phí thường niên thẻ tín dụng")

    assert result.refused is False
    assert result.citations == ["DOC:p1:c0"]


def test_the_answer_prefers_a_sentence_with_a_number():
    text = "Điều khoản chung áp dụng cho mọi sản phẩm. Phí thường niên là 200.000 đồng mỗi năm."
    index = index_with(text)

    result = ExtractiveAnswerer(index, min_overlap=0.1).answer("phí thường niên là bao nhiêu")

    assert "200.000" in result.text


def test_answer_restricts_retrieval_to_a_named_document():
    chunks = [
        Chunk(
            "POL-001:p1:c0",
            "POL-001",
            1,
            "Phí",
            "Phí thường niên là bao nhiêu tiền của thẻ tín dụng: 200.000 đồng.",
        ),
        Chunk(
            "POL-002:p1:c0",
            "POL-002",
            1,
            "Phí",
            "Thẻ ghi nợ: phí 100.000 đồng.",
        ),
    ]

    result = ExtractiveAnswerer(HybridIndex(chunks), min_overlap=0.1).answer(
        "Theo POL-002, phí thường niên là bao nhiêu?"
    )

    assert result.citations == ["POL-002:p1:c0"]


def test_empty_index_refuses_instead_of_crashing():
    result = ExtractiveAnswerer(HybridIndex([])).answer("bất kỳ")

    assert result.refused is True
