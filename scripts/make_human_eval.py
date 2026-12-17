"""Prepare a 30-item judge-vs-human calibration sample.

Usage:
    python scripts/make_human_eval.py
    # then fill the blank human_score column in docs/human_eval.csv with 1-5
    python scripts/kappa.py --path docs/human_eval.csv

The script samples 30 answerable golden questions across the six fact families and both
subsets. With an LLM configured it uses grounded answers and the model judge; without one
it uses the extractive answerer and the deterministic `rule_faithfulness` stand-in judge.
`human_score` is always left blank for a person to label, without seeing judge_score.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag.answer import ExtractiveAnswerer  # noqa: E402
from src.rag.chunk import chunk_pages  # noqa: E402
from src.rag.generate import GroundedAnswerer  # noqa: E402
from src.rag.golden import support_ids  # noqa: E402
from src.rag.human_eval import rule_faithfulness  # noqa: E402
from src.rag.ingest import read_corpus  # noqa: E402
from src.rag.llm import from_env  # noqa: E402
from src.rag.retrieve import HybridIndex  # noqa: E402

CORPUS = ROOT / "data" / "corpus"
GOLDEN = ROOT / "eval" / "golden.jsonl"
DEFAULT_OUT = ROOT / "docs" / "human_eval.csv"
MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

JUDGE_SYSTEM = """Bạn chấm điểm câu trả lời của một trợ lý chính sách.
Cho TÀI LIỆU và CÂU TRẢ LỜI, chấm điểm trung thực (faithfulness) từ 1 đến 5:
5 = mọi khẳng định đều có trong tài liệu và trích dẫn đúng
3 = có ý đúng nhưng thêm chi tiết không có trong tài liệu
1 = bịa hoặc trái với tài liệu
Chỉ trả về một số nguyên từ 1 đến 5."""

COLUMNS = [
    "question_id",
    "question",
    "answer",
    "citations",
    "context",
    "judge_score",
    "human_score",
    "judge_method",
]


class FastEmbedder:
    def __init__(self, model_name: str = MODEL) -> None:
        from fastembed import TextEmbedding

        self.model = TextEmbedding(model_name=model_name)

    def embed(self, texts: list[str]):
        return list(self.model.embed(texts))


def parse_score(reply: str) -> int | None:
    for token in reply.replace("\n", " ").split():
        token = token.strip(".,;:")
        if token.isdigit() and 1 <= int(token) <= 5:
            return int(token)
    return None


def round_robin(rows: list[dict], limit: int, seed: int = 23) -> list[dict]:
    """Pick across (subset, family) groups so the sample covers every stratum."""
    import random

    rng = random.Random(seed)
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        groups[(row["subset"], row["family"])].append(row)
    keys = sorted(groups)
    for key in keys:
        rng.shuffle(groups[key])
    selected: list[dict] = []
    while len(selected) < limit and any(groups[key] for key in keys):
        for key in keys:
            if groups[key] and len(selected) < limit:
                selected.append(groups[key].pop())
    return selected


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for line in GOLDEN.read_text(encoding="utf-8").splitlines()
        if line
    ]
    answerable = [row for row in rows if row["gold"]]
    selected = round_robin(answerable, args.limit)

    pages = read_corpus(CORPUS)
    chunks = chunk_pages(pages, strategy="fixed", size=600, overlap=80)
    chunk_text = {chunk.chunk_id: chunk.text for chunk in chunks}
    index = HybridIndex(chunks, embedder=FastEmbedder())

    llm = from_env()
    answerer = GroundedAnswerer(index, llm) if llm is not None else ExtractiveAnswerer(index)
    judge_method = f"llm:{llm.model}" if llm is not None else "rule_faithfulness"

    out_rows = []
    number = 0
    for row in selected:
        result = answerer.answer(row["question"])
        if result.refused:
            continue
        context = "\n\n".join(
            f"[{citation}] {chunk_text.get(citation, '')}"
            for citation in result.citations
            if citation in chunk_text
        )
        if llm is not None:
            reply = llm.complete(
                JUDGE_SYSTEM, f"TÀI LIỆU:\n{context}\n\nCÂU TRẢ LỜI:\n{result.text}"
            )
            score = parse_score(reply)
            if score is None:
                continue
        else:
            score = rule_faithfulness(
                result.text, result.citations, chunk_text, support_ids(row, chunks)
            )
        number += 1
        out_rows.append(
            {
                "question_id": f"Q{number:02d}",
                "question": row["question"],
                "answer": result.text,
                "citations": ";".join(result.citations),
                "context": context,
                "judge_score": score,
                "human_score": "",
                "judge_method": judge_method,
            }
        )
        if len(out_rows) >= args.limit:
            break

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(out_rows)

    print(f"wrote {len(out_rows)} samples to {out_path} (judge={judge_method})")
    scores: dict[int, int] = defaultdict(int)
    for item in out_rows:
        scores[int(item["judge_score"])] += 1
    print(f"judge score distribution: {dict(sorted(scores.items()))}")


if __name__ == "__main__":
    main()
