"""Server-sent events for /chat/stream.

The answer is validated (including the citation guard) before any token is sent, so an
uncited answer is still refused. This is chunked delivery of a validated answer, not
token streaming from the model.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.api.main import ChatResponse


def split_answer(answer: str) -> list[str]:
    words = answer.split()
    if not words:
        return []
    return [f"{word} " for word in words[:-1]] + [words[-1]]


def sse_events(response: ChatResponse) -> Iterator[str]:
    meta = {
        "trace_id": response.trace_id,
        "tool": response.tool,
        "refused": response.refused,
        "mode": response.mode,
        "citations": list(response.citations),
    }
    yield f"event: meta\ndata: {json.dumps(meta, ensure_ascii=False)}\n\n"
    for piece in split_answer(response.answer):
        yield f"event: token\ndata: {json.dumps({'text': piece}, ensure_ascii=False)}\n\n"
    yield "event: done\ndata: {}\n\n"
