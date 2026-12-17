
"""Supporting chunks are found by answer hint, not by a config-specific chunk id."""

from src.rag.chunk import Chunk
from src.rag.golden import support_ids


def make_chunks():
    return [
        Chunk("d1:p1:c0", "d1", 1, "", "Phí thường niên là 200.000 đồng."),
        Chunk("d2:p1:c0", "d2", 1, "", "Phí thường niên là 200.000 đồng."),
    ]


def test_support_ids_finds_every_chunk_containing_the_hint():
    row = {"answer_hint": "200.000", "subset": "unnamed"}

    assert support_ids(row, make_chunks()) == ["d1:p1:c0", "d2:p1:c0"]


def test_support_ids_restricts_named_doc_rows_to_the_document():
    row = {"answer_hint": "200.000", "subset": "named-doc", "doc_id": "d2"}

    assert support_ids(row, make_chunks()) == ["d2:p1:c0"]


def test_unanswerable_rows_have_no_support():
    assert support_ids({"subset": "unanswerable"}, make_chunks()) == []
