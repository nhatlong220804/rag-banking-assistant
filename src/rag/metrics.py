"""Retrieval quality metrics: did we find it, how high, and was the citation real."""

from __future__ import annotations

from collections.abc import Sequence


def recall_at_k(retrieved: Sequence[str], gold: Sequence[str], k: int = 5) -> float:
    """1.0 when any gold chunk is inside the top k."""
    if not gold:
        raise ValueError("gold cannot be empty")
    return 1.0 if set(retrieved[:k]) & set(gold) else 0.0


def mrr(retrieved: Sequence[str], gold: Sequence[str]) -> float:
    """Reciprocal rank of the first gold chunk, 0 when absent."""
    gold_set = set(gold)
    for position, chunk_id in enumerate(retrieved, start=1):
        if chunk_id in gold_set:
            return 1.0 / position
    return 0.0


def citation_precision(citations: Sequence[str], supporting: Sequence[str]) -> float:
    """Share of cited chunks that actually contain the answer."""
    if not citations:
        return 0.0
    support = set(supporting)
    return sum(1 for citation in citations if citation in support) / len(citations)
