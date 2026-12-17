"""Supporting-chunk lookup that does not depend on the chunking strategy.

A golden row names a document, a fact family and the expected value. A chunk supports the
row when it belongs to that document, contains the family's evidence cue, and states the
value as a whole fact (``1 ngày`` must not match ``10 ngày``; ``200.000 đồng`` must carry the
currency unit). Grading on text spans rather than chunk ids lets fixed and heading chunking
be compared on the same questions.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Protocol

EVIDENCE_CUES = {
    "fee": "Mức phí áp dụng cho",
    "limit": "Hạn mức tối đa",
    "income": "thu nhập tối thiểu",
    "process": "Thời gian xử lý tối đa",
    "return": "bị trả lại trong",
    "dispute": "thông báo trong",
}


class HasChunk(Protocol):
    chunk_id: str
    doc_id: str
    text: str


def fact_pattern(kind: str, hint: str) -> re.Pattern[str]:
    if kind == "days":
        return re.compile(rf"(?<!\d){re.escape(hint)}\s*ngày")
    return re.compile(rf"(?<![\d.,]){re.escape(hint)}\s*đồng")


def support_ids(row: dict, chunks: Sequence[HasChunk]) -> list[str]:
    hint = str(row.get("answer_hint", ""))
    if not hint:
        return []
    cue = EVIDENCE_CUES.get(str(row.get("family", "")), "")
    kind = str(row.get("type", "amount"))
    doc_id = row.get("doc_id")
    pattern = fact_pattern(kind, hint)
    return [
        chunk.chunk_id
        for chunk in chunks
        if cue
        and cue in chunk.text
        and pattern.search(chunk.text)
        and (not doc_id or chunk.doc_id == doc_id)
    ]
