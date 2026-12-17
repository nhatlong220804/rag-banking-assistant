
"""Query cache: normalization, LRU eviction, hit-rate stats, and Tools wiring."""

from src.rag.cache import QueryCache, normalize


def test_normalize_collapses_case_and_whitespace():
    assert normalize("  Phí   THƯỜNG niên ") == "phí thường niên"


def test_a_repeated_query_is_a_hit_regardless_of_case():
    cache = QueryCache()
    cache.put("Phí thường niên", "value")

    assert cache.get("  phí   THƯỜNG NIÊN ") == "value"
    assert cache.stats()["hits"] == 1
    assert cache.stats()["misses"] == 0


def test_eviction_drops_the_least_recently_used_entry():
    cache = QueryCache(max_size=2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.get("a")
    cache.put("c", 3)

    assert cache.get("b") is None
    assert cache.get("a") == 1
    assert cache.get("c") == 3


def test_stats_report_hit_rate():
    cache = QueryCache()
    cache.get("x")
    cache.put("x", 1)
    cache.get("x")

    stats = cache.stats()
    assert stats["hits"] == 1
    assert stats["misses"] == 1
    assert stats["hit_rate"] == 0.5


def test_tools_cache_a_repeated_policy_question(tmp_path):
    from src.agent.tools import Tools
    from src.rag.chunk import Chunk
    from src.rag.retrieve import HybridIndex

    class CountingAnswerer:
        def __init__(self):
            self.calls = 0

        def answer(self, question):
            self.calls += 1
            return type(
                "Answer", (), {"text": "200.000 đồng", "citations": ["DOC:p1:c0"], "refused": False}
            )()

    index = HybridIndex([Chunk("DOC:p1:c0", "DOC", 1, "Phí", "Phí là 200.000 đồng.")])
    tools = Tools(index, tmp_path / "facts.db")
    tools.answerer = CountingAnswerer()

    first = tools.search_policy("Phí thường niên là bao nhiêu?")
    second = tools.search_policy("  phí THƯỜNG niên   là bao nhiêu? ")

    assert first["answer"] == second["answer"]
    assert tools.answerer.calls == 1
    assert tools.cache_stats()["hits"] == 1
