"""Send a query to the index that can actually answer it.

BM25 wins when the question carries an identifier; dense wins when it carries a
paraphrase. Fusing both unconditionally dilutes whichever one was right, which is
the effect measured in `reports/m1-retrieval.md`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

DOC_ID = re.compile(r"\b[A-Z]{2,5}-\d{2,4}\b")
QUOTED = re.compile(r'"[^"]{2,}"')


def doc_id(query: str) -> str | None:
    """The document identifier named in the query, if any."""
    match = DOC_ID.search(query)
    return match.group(0) if match else None


def product_doc_id(query: str, products: Mapping[str, str]) -> str | None:
    """The document whose product name is mentioned in the query, if any.

    When several product names occur in the query, the longest one wins so a specific
    variant is not confused with a shorter base name.
    """
    lowered = query.lower()
    matches = [
        (name, document)
        for document, name in products.items()
        if name and name.lower() in lowered
    ]
    if not matches:
        return None
    return max(matches, key=lambda item: len(item[0]))[1]


def route(query: str) -> str:
    """Return one of 'bm25', 'dense', 'hybrid' for this query."""
    if DOC_ID.search(query) or QUOTED.search(query):
        return "bm25"
    return "hybrid"
