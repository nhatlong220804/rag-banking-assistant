"""Generate a golden set from the corpus so retrieval can be measured.

The questions are templated from facts that exist in the chunks, which makes them
easier than real user questions. The report says so; the value here is a repeatable
signal, not a claim about production accuracy.
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag.chunk import chunk_pages  # noqa: E402
from src.rag.ingest import read_corpus  # noqa: E402

CORPUS = ROOT / "data" / "corpus"
GOLDEN = ROOT / "eval" / "golden.jsonl"
AMOUNT = re.compile(r"([\d]{1,3}(?:[.,]\d{3})+)\s*đồng")
DAYS = re.compile(r"(\d+)\s*ngày")

UNANSWERABLE = [
    "Lãi suất tiết kiệm kỳ hạn 13 tháng tại chi nhánh Đà Nẵng là bao nhiêu?",
    "Ngân hàng có hỗ trợ mở thẻ tại sân bay Tân Sơn Nhất không?",
    "Phí chuyển tiền sang ngân hàng ở Singapore là bao nhiêu?",
    "Hạn mức rút tiền tại ATM ở Nhật Bản là bao nhiêu?",
    "Thời gian hoàn tiền khi huỷ vé máy bay là bao lâu?",
    "Có ưu đãi nào cho sinh viên dưới 18 tuổi không?",
    "Lãi suất vay mua ô tô điện là bao nhiêu?",
    "Ngân hàng có chi nhánh ở Melbourne không?",
    "Phí quản lý tài khoản ngoại tệ EUR là bao nhiêu?",
    "Hạn mức thấu chi cho doanh nghiệp vừa và nhỏ là bao nhiêu?",
]


def facts(chunk) -> list[tuple[str, str]]:
    text = chunk.text
    found: list[tuple[str, str]] = []
    for amount in AMOUNT.findall(text):
        found.append(("amount", amount))
    for days in DAYS.findall(text):
        found.append(("days", days))
    return found


def question_for(chunk, kind: str, value: str, with_doc_id: bool) -> str:
    """Half the questions leak the document id, which only a lexical index can use."""
    section = chunk.section or "quy định này"
    prefix = f"Theo {chunk.doc_id}, " if with_doc_id else ""
    if kind == "amount":
        return f"{prefix}mức phí hoặc hạn mức trong mục {section} là bao nhiêu?"
    return f"{prefix}thời hạn trong mục {section} là bao nhiêu ngày?"


def main() -> None:
    rng = random.Random(11)
    pages = read_corpus(CORPUS)
    chunks = chunk_pages(pages, strategy="heading", size=600, overlap=80)

    candidates = []
    for chunk in chunks:
        for kind, value in facts(chunk):
            candidates.append((chunk, kind, value))

    # Every chunk that states the same value is a valid answer when the question
    # does not name the document.
    by_value: dict[str, list[str]] = {}
    for chunk, _kind, value in candidates:
        by_value.setdefault(value, []).append(chunk.chunk_id)

    rng.shuffle(candidates)
    rows = []
    for chunk, kind, value in candidates[:120]:
        with_doc_id = rng.random() < 0.5
        rows.append(
            {
                "question": question_for(chunk, kind, value, with_doc_id),
                "gold": [chunk.chunk_id] if with_doc_id else by_value[value],
                "type": kind,
                "subset": "named-doc" if with_doc_id else "unnamed",
                "doc_id": chunk.doc_id,
                "answer_hint": value,
            }
        )

    for question in UNANSWERABLE:
        rows.append(
            {
                "question": question,
                "gold": [],
                "type": "unanswerable",
                "subset": "unanswerable",
            }
        )

    # 20% held-out slice, deterministic by position. A post-hoc split cannot undo the
    # tuning already done on the full set, so held-out numbers are a sanity check rather
    # than a clean before-tuning measurement.
    for index, row in enumerate(rows):
        row["split"] = "held-out" if index % 5 == 0 else "dev"

    GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    with GOLDEN.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"wrote {len(rows)} questions to {GOLDEN}")
    print(f"chunks={len(chunks)} answerable={sum(1 for r in rows if r['gold'])}")


if __name__ == "__main__":
    main()
