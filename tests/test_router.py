
"""Routing: identifiers to BM25, paraphrase to hybrid."""

from src.rag.router import doc_id, product_doc_id, route


def test_product_name_maps_to_the_document():
    products = {"POL-001": "Thẻ tín dụng Cơ bản", "POL-002": "Thẻ tín dụng Bạc"}

    assert (
        product_doc_id("Mức phí của thẻ tín dụng bạc là bao nhiêu?", products) == "POL-002"
    )


def test_product_name_is_none_when_no_known_product_is_named():
    products = {"POL-001": "Thẻ tín dụng Cơ bản"}

    assert product_doc_id("phí thường niên của thẻ là bao nhiêu?", products) is None


def test_doc_id_extracts_the_named_document():
    assert doc_id("Theo POL-012, phí thường niên là bao nhiêu?") == "POL-012"


def test_doc_id_is_none_without_an_identifier():
    assert doc_id("mức phí thường niên của thẻ tín dụng là bao nhiêu?") is None


def test_a_document_identifier_routes_to_bm25():
    assert route("Theo POL-012, phí thường niên là bao nhiêu?") == "bm25"


def test_a_quoted_phrase_routes_to_bm25():
    assert route('quy định về "thời hạn xử lý" là gì?') == "bm25"


def test_a_plain_question_routes_to_hybrid():
    assert route("mức phí thường niên của thẻ tín dụng là bao nhiêu?") == "hybrid"


def test_a_number_that_is_not_an_identifier_does_not_route_to_bm25():
    assert route("giao dịch 123456 đồng bị treo thì xử lý thế nào?") == "hybrid"
