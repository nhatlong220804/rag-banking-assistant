
"""Routing: identifiers to BM25, paraphrase to hybrid."""

from src.rag.router import route


def test_a_document_identifier_routes_to_bm25():
    assert route("Theo POL-012, phí thường niên là bao nhiêu?") == "bm25"


def test_a_quoted_phrase_routes_to_bm25():
    assert route('quy định về "thời hạn xử lý" là gì?') == "bm25"


def test_a_plain_question_routes_to_hybrid():
    assert route("mức phí thường niên của thẻ tín dụng là bao nhiêu?") == "hybrid"


def test_a_number_that_is_not_an_identifier_does_not_route_to_bm25():
    assert route("giao dịch 123456 đồng bị treo thì xử lý thế nào?") == "hybrid"
