"""Extractive answers with citations.

There is no LLM key in this project, so the default answerer quotes the sentence that best
matches the question and contains the requested unit (days for a duration question, đồng for
an amount question). The interface is the same one an LLM would sit behind; the extractive
version is what the evaluation measures, and it is honest about being extractive.

Refusal is decided by lexical overlap, not by the retrieval score: RRF scores are
not comparable across modes, and BM25 returns 0 when every chunk contains the term.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.rag.retrieve import HybridIndex, tokenize
from src.rag.router import DOC_ID, doc_id, product_doc_id, route

REFUSAL = "Không đủ thông tin trong tài liệu."
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n+")
DAYS_UNIT = re.compile(r"\d+\s*ngày")
AMOUNT_UNIT = re.compile(r"\d[\d.,]*\s*đồng")

# Function words that make every question look similar if counted.
STOPWORDS = {
    "là", "bao", "nhiêu", "của", "và", "có", "trong", "mục", "theo", "cho", "với",
    "thì", "khi", "nào", "gì", "được", "không", "một", "các", "những", "tại", "để",
    "ra", "vào", "trên", "dưới", "từ", "đến", "hoặc", "nếu", "đã", "sẽ", "đang",
    "rất", "cũng", "như", "về", "ở", "đây", "đó", "thế", "này", "điều", "ngày",
}


@dataclass
class Answer:
    text: str
    citations: list[str] = field(default_factory=list)
    refused: bool = False
    overlap: float = 0.0
    scores: list[tuple[str, float]] = field(default_factory=list)


class ExtractiveAnswerer:
    def __init__(self, index: HybridIndex, min_overlap: float = 0.3, k: int = 5) -> None:
        self.index = index
        self.min_overlap = min_overlap
        self.k = k

    def answer(self, question: str) -> Answer:
        target = doc_id(question) or product_doc_id(question, self.index.products)
        if self.index.products and target is None:
            return Answer(text=REFUSAL, refused=True)
        hits = self.index.search(question, k=self.k, mode=route(question), doc_id=target)
        if not hits:
            return Answer(text=REFUSAL, refused=True)

        scores = [(hit.chunk.chunk_id, float(hit.score)) for hit in hits]
        best_hit, sentence = self._select(hits, question)
        overlap = self._overlap(question, best_hit.chunk.text)
        if overlap < self.min_overlap:
            return Answer(
                text=REFUSAL,
                refused=True,
                overlap=overlap,
                scores=scores,
            )

        return Answer(
            text=sentence,
            citations=[best_hit.chunk.chunk_id],
            overlap=overlap,
            scores=scores,
        )

    @staticmethod
    def _wanted_unit(question: str) -> re.Pattern[str] | None:
        lowered = question.lower()
        if "ngày" in lowered or "bao lâu" in lowered:
            return DAYS_UNIT
        if "bao nhiêu" in lowered:
            return AMOUNT_UNIT
        return None

    @classmethod
    def _select(cls, hits, question: str) -> tuple:
        """Pick the best-matching sentence across the retrieved chunks."""
        cleaned = DOC_ID.sub(" ", question)
        wanted = {token for token in tokenize(cleaned) if token not in STOPWORDS}
        unit = cls._wanted_unit(question)
        sentences = []
        for rank, hit in enumerate(hits):
            for order, part in enumerate(SENTENCE_BREAK.split(hit.chunk.text)):
                text = part.strip()
                if text:
                    sentences.append((rank, order, hit, text))
        if not sentences:
            hit = hits[0]
            return hit, hit.chunk.text.strip()

        preferred = [item for item in sentences if unit is None or unit.search(item[3])]
        pool = preferred or sentences

        def score(item) -> tuple[float, int, int]:
            rank, order, _hit, text = item
            overlap = len(wanted & set(tokenize(text))) / max(len(wanted), 1)
            return overlap, -rank, -order

        best = max(pool, key=score)
        return best[2], best[3]

    @staticmethod
    def _overlap(question: str, text: str) -> float:
        wanted = {token for token in tokenize(question) if token not in STOPWORDS}
        have = set(tokenize(text))
        if not wanted:
            return 0.0
        return len(wanted & have) / len(wanted)
