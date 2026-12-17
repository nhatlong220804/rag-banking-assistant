"""Supporting-chunk lookup that does not depend on the chunking strategy.

Golden `gold` ids were generated with one chunking config; comparing them against another
config's ids compares different text spans that may share a name. Grading by whether the
chunk text contains the answer hint (and matches the named document) works across configs.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


class HasChunk(Protocol):
    chunk_id: str
    doc_id: str
    text: str


def support_ids(row: dict, chunks: Sequence[HasChunk]) -> list[str]:
    hint = row.get("answer_hint", "")
    if not hint:
        return []
    named_doc = row.get("subset") == "named-doc"
    doc_id = row.get("doc_id")
    return [
        chunk.chunk_id
        for chunk in chunks
        if hint in chunk.text and (not named_doc or chunk.doc_id == doc_id)
    ]
