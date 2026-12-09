
"""Tool surface: narrow SQL, routing, and refusal through the answerer."""

import sqlite3

import pytest

from src.agent.router import choose
from src.agent.tools import Tools
from src.rag.chunk import Chunk
from src.rag.retrieve import HybridIndex


def make_tools(tmp_path):
    db = tmp_path / "facts.db"
    with sqlite3.connect(db) as connection:
        connection.execute("CREATE TABLE facts (doc_id TEXT, page INT, kind TEXT, value TEXT)")
        connection.executemany(
            "INSERT INTO facts VALUES (?, ?, ?, ?)",
            [("D1", 1, "amount", "200.000"), ("D2", 2, "amount", "50.000"), ("D3", 1, "days", "7")],
        )
    index = HybridIndex([Chunk("DOC:p1:c0", "DOC", 1, "Phí", "Phí thường niên là 200.000 đồng.")])
    return Tools(index, db)


def test_count_facts_returns_the_rows_for_a_kind(tmp_path):
    assert make_tools(tmp_path).count_facts("amount")["count"] == 2


def test_count_facts_rejects_an_unknown_kind(tmp_path):
    with pytest.raises(ValueError, match="amount"):
        make_tools(tmp_path).count_facts("delete")


def test_count_facts_reports_a_missing_database(tmp_path):
    index = HybridIndex([])
    with pytest.raises(FileNotFoundError):
        Tools(index, tmp_path / "nope.db").count_facts("amount")


def test_router_sends_counting_questions_to_sql():
    assert choose("có bao nhiêu tài liệu quy định về phí?") == "count_facts"


def test_router_sends_policy_questions_to_search():
    assert choose("phí thường niên là bao nhiêu?") == "search_policy"
