"""Parse policy PDFs into pages, dropping repeated headers and footers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pymupdf


@dataclass(frozen=True)
class Page:
    doc_id: str
    number: int
    text: str


def _repeated_lines(pages: list[str], threshold: float = 0.6) -> set[str]:
    """Lines present on most pages are furniture, not content."""
    if len(pages) < 2:
        return set()
    counts: dict[str, int] = {}
    for text in pages:
        for line in {line.strip() for line in text.splitlines() if line.strip()}:
            counts[line] = counts.get(line, 0) + 1
    limit = max(2, int(len(pages) * threshold))
    return {line for line, count in counts.items() if count >= limit}


def clean_pages(pages: list[str]) -> list[str]:
    furniture = _repeated_lines(pages)
    cleaned = []
    for text in pages:
        kept = [
            line
            for line in text.splitlines()
            if line.strip() and line.strip() not in furniture
        ]
        cleaned.append("\n".join(kept))
    return cleaned


def read_pdf(path: str | Path, doc_id: str | None = None) -> list[Page]:
    path = Path(path)
    identifier = doc_id or path.stem
    with pymupdf.open(path) as pdf:
        raw = [page.get_text() for page in pdf]
    cleaned = clean_pages(raw)
    return [
        Page(doc_id=identifier, number=index + 1, text=text)
        for index, text in enumerate(cleaned)
        if text.strip()
    ]


def read_corpus(directory: str | Path) -> list[Page]:
    directory = Path(directory)
    pages: list[Page] = []
    for path in sorted(directory.glob("*.pdf")):
        pages.extend(read_pdf(path, doc_id=path.stem))
    return pages
