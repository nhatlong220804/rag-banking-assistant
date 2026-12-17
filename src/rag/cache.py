"""Normalized-query cache so repeated questions skip retrieval and generation."""

from __future__ import annotations

import re
from collections import OrderedDict
from typing import Generic, TypeVar

T = TypeVar("T")
SPACE = re.compile(r"\s+")


def normalize(query: str) -> str:
    return SPACE.sub(" ", query.strip().lower())


class QueryCache(Generic[T]):
    def __init__(self, max_size: int = 256) -> None:
        self.max_size = max_size
        self._store: OrderedDict[str, T] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, query: str) -> T | None:
        key = normalize(query)
        if key in self._store:
            self.hits += 1
            self._store.move_to_end(key)
            return self._store[key]
        self.misses += 1
        return None

    def put(self, query: str, value: T) -> None:
        key = normalize(query)
        self._store[key] = value
        self._store.move_to_end(key)
        while len(self._store) > self.max_size:
            self._store.popitem(last=False)

    def stats(self) -> dict:
        total = self.hits + self.misses
        return {
            "hits": self.hits,
            "misses": self.misses,
            "size": len(self._store),
            "hit_rate": self.hits / total if total else 0.0,
        }
