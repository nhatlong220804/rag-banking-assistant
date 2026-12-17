"""Hybrid retrieval: BM25 for exact terms, dense for paraphrase, RRF to combine."""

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
        if mode in {"bm25", "hybrid"}:
            bm25 = self.bm25_scores(query)
            scores += _rrf(self._ranks(bm25)) if mode == "hybrid" else bm25
        if mode in {"dense", "hybrid"}:
            dense = self.dense_scores(query)
            if dense.size:
                scores += _rrf(self._ranks(dense)) if mode == "hybrid" else dense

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


def _rrf(contributions: np.ndarray) -> np.ndarray:
    return contributions.astype(np.float32)
