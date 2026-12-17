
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


def test_days_question_quotes_a_day_sentence_not_an_amount_sentence():
    text = "Mức phí là 200.000 đồng mỗi lần. Thời gian xử lý tối đa là 7 ngày làm việc."
    index = index_with(text)

    result = ExtractiveAnswerer(index, min_overlap=0.1).answer(
        "thời gian xử lý tối đa là bao nhiêu ngày?"
    )

    assert "7 ngày" in result.text
    assert "200.000" not in result.text


def test_answer_picks_the_sentence_that_matches_the_question_not_just_any_digit():
    text = (
        "Thiếu giấy tờ thì yêu cầu bị trả lại trong 2 ngày. "
        "Thời gian xử lý tối đa là 5 ngày làm việc kể từ khi nhận đủ hồ sơ hợp lệ."
    )
    index = index_with(text)

    result = ExtractiveAnswerer(index, min_overlap=0.1).answer(
        "thời gian xử lý tối đa là bao nhiêu ngày?"
    )

    assert "5 ngày" in result.text


def test_question_without_known_document_or_product_is_refused():
    chunk = Chunk(
        "POL-001:p1:c0",
        "POL-001",
        1,
        "Phí",
        "Phí thường niên của thẻ tín dụng cơ bản là 200.000 đồng.",
        product="Thẻ tín dụng Cơ bản",
    )

    result = ExtractiveAnswerer(HybridIndex([chunk]), min_overlap=0.1).answer(
        "phí thường niên của thẻ tín dụng là bao nhiêu?"
    )

    assert result.refused is True


def test_product_name_restricts_retrieval_to_that_document():
    chunks = [
        Chunk(
            "POL-001:p1:c0",
            "POL-001",
            1,
            "Phí",
            "Phí thường niên là bao nhiêu tiền của thẻ tín dụng cơ bản: 200.000 đồng.",
            product="Thẻ tín dụng Cơ bản",
        ),
        Chunk(
            "POL-002:p1:c0",
            "POL-002",
            1,
            "Phí",
            "Mức phí của thẻ tín dụng bạc là 100.000 đồng.",
            product="Thẻ tín dụng Bạc",
        ),
    ]

    result = ExtractiveAnswerer(HybridIndex(chunks), min_overlap=0.1).answer(
        "mức phí thường niên của thẻ tín dụng bạc là bao nhiêu?"
    )

    assert result.citations == ["POL-002:p1:c0"]


def test_empty_index_refuses_instead_of_crashing():
    result = ExtractiveAnswerer(HybridIndex([])).answer("bất kỳ")

    assert result.refused is True
