
"""Resilience: a broken LLM falls back to extractive; missing fact db is a 503."""

import sqlite3
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from src.agent.tools import Tools
from src.api import main
from src.guardrails.limits import RateLimiter
from src.rag.chunk import Chunk
from src.rag.retrieve import HybridIndex


class BrokenLLM:
    def complete(self, system, user):
        raise TimeoutError("llm timed out")


def make_index():
    return HybridIndex(
        [Chunk("DOC:p1:c0", "DOC", 1, "Phí", "Phí thường niên của thẻ tín dụng là 200.000 đồng.")]
    )


def test_a_failing_llm_falls_back_to_the_extractive_answerer(tmp_path):
    db = tmp_path / "facts.db"
    with sqlite3.connect(db) as connection:
        connection.execute("CREATE TABLE facts (doc_id TEXT, page INT, kind TEXT, value TEXT)")
    tools = Tools(make_index(), db, llm=BrokenLLM())

    result = tools.search_policy("phí thường niên thẻ tín dụng là bao nhiêu")

    assert result["refused"] is False
    assert result["mode"] == "extractive_fallback"
    assert "200.000" in result["answer"]
    assert result["citations"] == ["DOC:p1:c0"]
    assert result["scores"][0][0] == "DOC:p1:c0"


def test_a_missing_fact_database_returns_503(monkeypatch, tmp_path):
    class MissingDbTools:
        def count_facts(self, kind):
            raise FileNotFoundError("missing")

    monkeypatch.setattr(
        main, "state", {"tools": MissingDbTools(), "limiter": RateLimiter()}
    )
    request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))

    with pytest.raises(HTTPException) as error:
        main.chat(
            main.ChatRequest(question="có bao nhiêu tài liệu quy định về phí?"),
            request,
        )

    assert error.value.status_code == 503
    assert error.value.detail == "fact_database_missing"
