"""Ingestion and chunking rules."""

from src.rag.chunk import chunk_pages
from src.rag.ingest import Page, clean_pages


def make_pages(texts: list[str]) -> list[Page]:
    return [Page(doc_id="DOC", number=index + 1, text=text) for index, text in enumerate(texts)]


def test_repeated_header_and_footer_are_removed():
    pages = [
        "NGÂN HÀNG SỐ\nNội dung một\nTrang 1",
        "NGÂN HÀNG SỐ\nNội dung hai\nTrang 2",
        "NGÂN HÀNG SỐ\nNội dung ba\nTrang 3",
    ]

    cleaned = clean_pages(pages)

    assert all("NGÂN HÀNG SỐ" not in text for text in cleaned)
    assert "Nội dung hai" in cleaned[1]


def test_a_line_unique_to_one_page_survives_cleaning():
    pages = ["A\nriêng trang này", "A\nkhác", "A\nkhác nữa"]

    cleaned = clean_pages(pages)

    assert "riêng trang này" in cleaned[0]


def test_a_repeated_content_paragraph_survives_cleaning():
    paragraph = (
        "Mức phí áp dụng cho hạn mức của thẻ ghi nợ cơ bản là 50,000 đồng mỗi lần, "
        "đã bao gồm thuế giá trị gia tăng."
    )
    pages = [
        f"NGÂN HÀNG SỐ\nTài liệu: DOC — Phiên bản 1\n{paragraph}\nTrang 1",
        f"NGÂN HÀNG SỐ\nTài liệu: DOC — Phiên bản 1\n{paragraph}\nTrang 2",
    ]

    cleaned = clean_pages(pages)

    assert all(paragraph in text for text in cleaned)
    assert all("NGÂN HÀNG SỐ" not in text for text in cleaned)
    assert all("Tài liệu: DOC" not in text for text in cleaned)


def test_fixed_chunks_do_not_exceed_the_size():
    text = "x" * 2000

    chunks = chunk_pages(make_pages([text]), strategy="fixed", size=500, overlap=50)

    assert all(len(chunk.text) <= 500 for chunk in chunks)
    assert len(chunks) >= 4


def test_heading_chunks_carry_the_section_name():
    text = "# Phí\nPhí thường niên 200.000 đồng.\n# Hạn mức\nHạn mức 50.000.000 đồng."

    chunks = chunk_pages(make_pages([text]), strategy="heading", size=200, overlap=20)

    sections = {chunk.section for chunk in chunks}
    assert "Phí" in sections
    assert "Hạn mức" in sections


def test_chunks_carry_the_page_product():
    pages = [Page(doc_id="DOC", number=1, text="# Phí\nNội dung", product="Thẻ thử nghiệm")]

    chunks = chunk_pages(pages, strategy="fixed", size=100, overlap=10)

    assert chunks and all(chunk.product == "Thẻ thử nghiệm" for chunk in chunks)


def test_chunk_ids_are_unique():
    chunks = chunk_pages(make_pages(["a" * 900, "b" * 900]), size=300, overlap=30)

    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)


def test_empty_page_produces_no_chunks():
    assert chunk_pages(make_pages(["   "])) == []


def test_overlap_must_be_smaller_than_size():
    import pytest

    with pytest.raises(ValueError, match="overlap"):
        chunk_pages(make_pages(["abc"]), size=100, overlap=100)
