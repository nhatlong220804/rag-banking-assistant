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
    product: str = ""


def _repeated_lines(pages: list[str], threshold: float = 0.6) -> set[str]:
    """Lines repeated at the top/bottom of most pages are furniture, not content.

    Only the first few and last few lines of a page are inspected. Policy paragraphs in the
    body can repeat verbatim across pages (same fee stated again); treating them as furniture
    would drop the evidence a citation needs.
    """
    if len(pages) < 2:
        return set()
    counts: dict[str, int] = {}
    for text in pages:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        candidates = set(lines[:2] + lines[-1:])
        for line in candidates:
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


def read_pdf(
    path: str | Path, doc_id: str | None = None, product: str = ""
) -> list[Page]:
    path = Path(path)
    identifier = doc_id or path.stem
    with pymupdf.open(path) as pdf:
        raw = [page.get_text() for page in pdf]
    cleaned = clean_pages(raw)
    return [
        Page(doc_id=identifier, number=index + 1, text=text, product=product)
        for index, text in enumerate(cleaned)
        if text.strip()
    ]


def _manifest_products(directory: Path) -> dict[str, str]:
    manifest = directory / "manifest.json"
    if not manifest.exists():
        return {}
    import json

    items = json.loads(manifest.read_text(encoding="utf-8"))
    return {
        item["doc_id"]: item.get("product", "")
        for item in items
        if isinstance(item, dict) and item.get("doc_id")
    }


def read_corpus(directory: str | Path) -> list[Page]:
    directory = Path(directory)
    products = _manifest_products(directory)
    pages: list[Page] = []
    for path in sorted(directory.glob("*.pdf")):
        pages.extend(
            read_pdf(path, doc_id=path.stem, product=products.get(path.stem, ""))
        )
    return pages
