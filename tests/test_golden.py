"""Supporting chunks are found by document, fact family, and value, not by a config id."""

from src.rag.chunk import Chunk
from src.rag.golden import support_ids


def make_chunks():
    return [
        Chunk(
            "d1:p1:c0",
            "d1",
            1,
            "",
            "Mức phí áp dụng cho hạn mức của thẻ A là 200.000 đồng mỗi lần.",
        ),
        Chunk(
            "d2:p1:c0",
            "d2",
            1,
            "",
            "Mức phí áp dụng cho hạn mức của thẻ B là 200.000 đồng mỗi lần.",
        ),
        Chunk(
            "d1:p2:c0",
            "d1",
            2,
            "",
            "Thời gian xử lý tối đa là 1 ngày làm việc kể từ khi nhận đủ hồ sơ.",
        ),
        Chunk(
            "d1:p3:c0",
            "d1",
            3,
            "",
            "Thời gian xử lý tối đa là 10 ngày làm việc kể từ khi nhận đủ hồ sơ.",
        ),
    ]


def test_support_ids_requires_the_target_document_even_for_unnamed_questions():
    row = {
        "answer_hint": "200.000",
        "type": "amount",
        "family": "fee",
        "subset": "unnamed",
        "doc_id": "d1",
    }

    assert support_ids(row, make_chunks()) == ["d1:p1:c0"]


def test_support_ids_matches_a_day_value_as_a_token_not_a_substring():
    row = {
        "answer_hint": "1",
        "type": "days",
        "family": "process",
        "subset": "unnamed",
        "doc_id": "d1",
    }

    assert support_ids(row, make_chunks()) == ["d1:p2:c0"]


def test_support_ids_requires_the_family_cue():
    row = {
        "answer_hint": "1",
        "type": "days",
        "family": "return",
        "subset": "unnamed",
        "doc_id": "d1",
    }
    chunks = [
        Chunk(
            "d1:p1:c0",
            "d1",
            1,
            "",
            "Thời gian xử lý tối đa là 1 ngày làm việc kể từ khi nhận đủ hồ sơ.",
        )
    ]

    assert support_ids(row, chunks) == []


def test_unanswerable_rows_have_no_support():
    assert support_ids({"subset": "unanswerable"}, make_chunks()) == []
