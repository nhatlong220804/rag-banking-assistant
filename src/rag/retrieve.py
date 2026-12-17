"""Hybrid retrieval: BM25 for exact terms, dense for paraphrase.

Fusion min-max normalises both signals per query and weights BM25 0.6 / dense 0.4; measured
on the 150-question golden set in reports/m1-retrieval.md (ADR 007).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from rank_bm25 import BM25Okapi

from src.rag.chunk import Chunk

TOKEN = re.compile(r"\w+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in TOKEN.findall(text)]


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[np.ndarray]: ...


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


class HybridIndex:
    def __init__(self, chunks: list[Chunk], embedder: Embedder | None = None) -> None:
        self.chunks = chunks
        self.products = {
            chunk.doc_id: chunk.product
            for chunk in chunks
            if getattr(chunk, "product", "")
        }
        self.tokens = [tokenize(chunk.text) for chunk in chunks]
        self.bm25 = BM25Okapi(self.tokens) if chunks else None
        self.embedder = embedder
        self.matrix = None
        if embedder is not None and chunks:
            vectors = np.asarray(
                list(embedder.embed([chunk.text for chunk in chunks])), dtype=np.float32
            )
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            self.matrix = vectors / np.clip(norms, 1e-9, None)

    def bm25_scores(self, query: str) -> np.ndarray:
        if self.bm25 is None:
            return np.zeros(0)
        return np.asarray(self.bm25.get_scores(tokenize(query)), dtype=np.float32)

    def dense_scores(self, query: str) -> np.ndarray:
        if self.matrix is None or self.embedder is None:
            return np.zeros(0)
        vector = np.asarray(list(self.embedder.embed([query]))[0], dtype=np.float32)
        vector = vector / max(float(np.linalg.norm(vector)), 1e-9)
        return self.matrix @ vector

    def search(
        self, query: str, k: int = 5, mode: str = "hybrid", doc_id: str | None = None
    ) -> list[Hit]:
        if not self.chunks:
            return []
        if mode not in {"bm25", "dense", "hybrid"}:
            raise ValueError("mode must be bm25, dense or hybrid")

        scores = np.zeros(len(self.chunks), dtype=np.float32)
        if mode == "hybrid":
            bm25 = _minmax(self.bm25_scores(query))
            dense = self.dense_scores(query)
            dense = _minmax(dense) if dense.size else np.zeros_like(bm25)
            scores = BM25_WEIGHT * bm25 + DENSE_WEIGHT * dense
        elif mode == "bm25":
            scores = self.bm25_scores(query)
        else:
            dense = self.dense_scores(query)
            if dense.size:
                scores = dense.astype(np.float32)

        if doc_id is not None:
            allowed = np.array([chunk.doc_id == doc_id for chunk in self.chunks], dtype=bool)
            if not allowed.any():
                return []
            scores = np.where(allowed, scores, -np.inf)

        order = np.argsort(scores)[::-1][:k]
        return [
            Hit(self.chunks[index], float(scores[index]))
            for index in order
            if np.isfinite(scores[index])
        ]

    @staticmethod
    def _ranks(scores: np.ndarray, rrf_k: int = 60) -> np.ndarray:
        """Reciprocal rank contributions, so an unbounded BM25 score cannot dominate."""
        order = np.argsort(scores)[::-1]
        ranks = np.empty_like(order)
        ranks[order] = np.arange(len(scores))
        return 1.0 / (rrf_k + ranks + 1)


BM25_WEIGHT = 0.6
DENSE_WEIGHT = 0.4


def _rrf(contributions: np.ndarray) -> np.ndarray:
    return contributions.astype(np.float32)


def _minmax(scores: np.ndarray) -> np.ndarray:
    """Scale one query's scores to [0, 1]; constant arrays become zeros."""
    if scores.size == 0:
        return scores.astype(np.float32)
    low = float(scores.min())
    high = float(scores.max())
    if high - low < 1e-9:
        return np.zeros_like(scores, dtype=np.float32)
    return ((scores - low) / (high - low)).astype(np.float32)
