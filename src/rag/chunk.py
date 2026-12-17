"""Chunk pages into retrievable units, two strategies so they can be compared."""

from __future__ import annotations

from dataclasses import dataclass

from src.rag.ingest import Page


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    page: int
    section: str
    text: str
    product: str = ""


def _fixed(text: str, size: int, overlap: int) -> list[str]:
    if size <= 0:
        raise ValueError("size must be positive")
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")

    pieces = []
    start = 0
    while start < len(text):
        pieces.append(text[start : start + size])
        if start + size >= len(text):
            break
        start += size - overlap
    return [piece.strip() for piece in pieces if piece.strip()]


def _heading_aware(text: str, size: int, overlap: int) -> list[tuple[str, str]]:
    """Split on markdown headings, then fall back to fixed windows inside a section."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in text.splitlines():
        if line.startswith("#"):
            sections.append((line.lstrip("# ").strip(), []))
        else:
            sections[-1][1].append(line)

    output: list[tuple[str, str]] = []
    for heading, lines in sections:
        body = "\n".join(lines).strip()
        if not body:
            continue
        for piece in _fixed(body, size, overlap):
            output.append((heading, piece))
    return output


def chunk_pages(
    pages: list[Page],
    strategy: str = "heading",
    size: int = 600,
    overlap: int = 80,
) -> list[Chunk]:
    if strategy not in {"fixed", "heading"}:
        raise ValueError("strategy must be 'fixed' or 'heading'")

    chunks: list[Chunk] = []
    for page in pages:
        if strategy == "fixed":
            pieces = [("", piece) for piece in _fixed(page.text, size, overlap)]
        else:
            pieces = _heading_aware(page.text, size, overlap)

        for index, (heading, piece) in enumerate(pieces):
            chunks.append(
                Chunk(
                    chunk_id=f"{page.doc_id}:p{page.number}:c{index}",
                    doc_id=page.doc_id,
                    page=page.number,
                    section=heading,
                    text=piece,
                    product=page.product,
                )
            )
    return chunks
