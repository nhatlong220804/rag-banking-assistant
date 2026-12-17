"""Send a query to the index that can actually answer it.

BM25 wins when the question carries an identifier; dense wins when it carries a
paraphrase. Fusing both unconditionally dilutes whichever one was right, which is
the effect measured in `reports/m1-retrieval.md`.
"""

from __future__ import annotations

import re

DOC_ID = re.compile(r"\b[A-Z]{2,5}-\d{2,4}\b")
QUOTED = re.compile(r'"[^"]{2,}"')


def doc_id(query: str) -> str | None:
    """The document identifier named in the query, if any."""
    match = DOC_ID.search(query)
    return match.group(0) if match else None


def route(query: str) -> str:
    """Return one of 'bm25', 'dense', 'hybrid' for this query."""
    if DOC_ID.search(query) or QUOTED.search(query):
        return "bm25"
    return "hybrid"
