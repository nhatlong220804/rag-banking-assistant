
"""SSE streaming: meta event, answer chunks, done event, empty answer."""

import json

from src.api.main import ChatResponse
from src.api.stream import split_answer, sse_events


def make_response(answer: str, citations=None):
    return ChatResponse(
        trace_id="t1",
        answer=answer,
        citations=citations or ["DOC:p1:c0"],
        tool="search_policy",
        refused=False,
        mode="extractive",
    )


def test_split_answer_keeps_every_word_and_trailing_space():
    pieces = split_answer("Phí là 200.000 đồng.")

    assert "".join(pieces) == "Phí là 200.000 đồng."


def test_split_answer_handles_an_empty_answer():
    assert split_answer("") == []


def test_sse_stream_starts_with_meta_and_ends_with_done():
    events = list(sse_events(make_response("Phí là 200.000 đồng.")))

    assert events[0].startswith("event: meta\n")
    assert events[-1].startswith("event: done\n")
    meta = json.loads(events[0].split("data: ", 1)[1])
    assert meta["trace_id"] == "t1"
    assert meta["citations"] == ["DOC:p1:c0"]
    tokens = [
        json.loads(event.split("data: ", 1)[1])["text"]
        for event in events
        if event.startswith("event: token")
    ]
    assert "".join(tokens) == "Phí là 200.000 đồng."
