"""Two tools, both deliberately narrow.

The SQL tool never accepts free-form SQL from the caller: it exposes one parameterised
query about the fact table. A read-only agent is only safe if the surface is small
enough to reason about.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from src.rag.answer import ExtractiveAnswerer
from src.rag.cache import QueryCache, normalize
from src.rag.generate import GroundedAnswerer
from src.rag.llm import estimate_cost
from src.rag.retrieve import HybridIndex


class Tools:
    def __init__(
        self,
        index: HybridIndex,
        db_path: str | Path,
        min_overlap: float = 0.2,
        llm=None,
        cache: QueryCache | None = None,
    ) -> None:
        self.index = index
        self.db_path = Path(db_path)
        self.llm = llm
        self.cache = cache if cache is not None else QueryCache()
        # With a model configured, answers are generated and citation-checked.
        # Without one, the extractive path quotes a sentence and cannot hallucinate.
        self.answerer = (
            GroundedAnswerer(index, llm) if llm is not None
            else ExtractiveAnswerer(index, min_overlap=min_overlap)
        )
        self.fallback = (
            ExtractiveAnswerer(index, min_overlap=min_overlap) if llm is not None else None
        )

    def search_policy(self, query: str, k: int = 5) -> dict:
        key = f"{k}|{normalize(query)}"
        cached = self.cache.get(key)
        if cached is not None:
            return dict(cached)

        try:
            answer = self.answerer.answer(query)
            mode = "grounded" if isinstance(self.answerer, GroundedAnswerer) else "extractive"
        except Exception:  # noqa: BLE001 - a failed LLM call must not fail the request
            if self.fallback is None:
                raise
            answer = self.fallback.answer(query)
            mode = "extractive_fallback"
        result = {
            "tool": "search_policy",
            "answer": answer.text,
            "citations": answer.citations,
            "scores": getattr(answer, "scores", []),
            "refused": answer.refused,
            "mode": mode,
        }
        self.cache.put(key, result)
        return result

    def cache_stats(self) -> dict:
        return self.cache.stats()

    def last_usage(self) -> dict:
        tokens_in = getattr(self.llm, "last_tokens_in", None)
        tokens_out = getattr(self.llm, "last_tokens_out", None)
        cost = (
            estimate_cost(tokens_in, tokens_out)
            if tokens_in is not None and tokens_out is not None
            else None
        )
        return {"tokens_in": tokens_in, "tokens_out": tokens_out, "cost_usd": cost}

    def count_facts(self, kind: str) -> dict:
        """Count extracted facts of a kind. `kind` is validated against an allowlist."""
        if kind not in {"amount", "days"}:
            raise ValueError("kind must be 'amount' or 'days'")
        if not self.db_path.exists():
            raise FileNotFoundError(f"fact database missing: {self.db_path}")

        with sqlite3.connect(self.db_path) as connection:
            total = connection.execute(
                "SELECT COUNT(*) FROM facts WHERE kind = ?", (kind,)
            ).fetchone()[0]

        return {"tool": "count_facts", "kind": kind, "count": int(total)}
