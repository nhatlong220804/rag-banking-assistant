"""Input length and rate limiting at the API boundary."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Callable

MAX_QUESTION_CHARS = 500


def exceeds_limit(text: str, limit: int = MAX_QUESTION_CHARS) -> bool:
    return len(text) > limit


class RateLimiter:
    """In-memory sliding window per caller key.

    A single-process guardrail: enough for the demo and for tests, not a replacement
    for a shared store once there is more than one worker.
    """

    def __init__(
        self,
        limit: int = 30,
        window: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if limit < 1 or window <= 0:
            raise ValueError("limit must be >= 1 and window > 0")
        self.limit = limit
        self.window = window
        self._clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = self._clock()
        hits = self._hits[key]
        cutoff = now - self.window
        while hits and hits[0] <= cutoff:
            hits.popleft()
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True
