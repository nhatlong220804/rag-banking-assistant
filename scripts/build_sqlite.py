"""Extract facts from the corpus into a small SQLite table for the SQL tool."""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag.chunk import chunk_pages  # noqa: E402
from src.rag.ingest import read_corpus  # noqa: E402

CORPUS = ROOT / "data" / "corpus"
DB = ROOT / "data" / "policies.db"
AMOUNT = re.compile(r"([\d]{1,3}(?:\.\d{3})+)\s*đồng")
DAYS = re.compile(r"(\d+)\s*ngày")


def main() -> None:
    pages = read_corpus(CORPUS)
    chunks = chunk_pages(pages, strategy="heading", size=600, overlap=80)

    rows = []
    for chunk in chunks:
        for value in AMOUNT.findall(chunk.text):
            rows.append((chunk.doc_id, chunk.page, "amount", value))
        for value in DAYS.findall(chunk.text):
            rows.append((chunk.doc_id, chunk.page, "days", value))

    DB.parent.mkdir(parents=True, exist_ok=True)
    DB.unlink(missing_ok=True)
    with sqlite3.connect(DB) as connection:
        connection.execute(
            "CREATE TABLE facts (doc_id TEXT, page INTEGER, kind TEXT, value TEXT)"
        )
        connection.executemany("INSERT INTO facts VALUES (?, ?, ?, ?)", rows)
        connection.commit()
        total = connection.execute("SELECT COUNT(*) FROM facts").fetchone()[0]

    print(f"wrote {DB} with {total} facts from {len(chunks)} chunks")


if __name__ == "__main__":
    main()
