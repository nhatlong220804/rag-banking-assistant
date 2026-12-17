"""Extractive answers with citations.

There is no LLM key in this project, so the default answerer quotes the sentence
that contains the number the question asks about. The interface is the same one an
LLM would sit behind; the extractive version is what the evaluation measures, and
it is honest about being extractive.

Refusal is decided by lexical overlap, not by the retrieval score: RRF scores are
not comparable across modes, and BM25 returns 0 when every chunk contains the term.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.rag.retrieve import HybridIndex, tokenize
from src.rag.router import doc_id, route

SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n+")

# Function words that make every question look similar if counted.
STOPWORDS = {
    "là", "bao", "nhiêu", "của", "và", "có", "trong", "mục", "theo", "cho", "với",
    "thì", "khi", "nào", "gì", "được", "không", "một", "các", "những", "tại", "để",
    "ra", "vào", "trên", "dưới", "từ", "đến", "hoặc", "nếu", "đã", "sẽ", "đang",
    "rất", "cũng", "như", "về", "ở", "đây", "đó", "thế", "này", "điều",
}
NUMBER = re.compile(r"\d")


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
        hits = self.index.search(
            question, k=self.k, mode=route(question), doc_id=doc_id(question)
        )
        if not hits:
            return Answer(text="Không đủ thông tin trong tài liệu.", refused=True)

        scores = [(hit.chunk.chunk_id, float(hit.score)) for hit in hits]
        best = self._pick(hits, question)
        overlap = self._overlap(question, best.chunk.text)
        if overlap < self.min_overlap:
            return Answer(
                text="Không đủ thông tin trong tài liệu.",
                refused=True,
                overlap=overlap,
                scores=scores,
            )

        return Answer(
            text=self._best_sentence(best.chunk.text, question),
            citations=[best.chunk.chunk_id],
            overlap=overlap,
            scores=scores,
        )

    @staticmethod
    def _pick(hits, question: str):
        """For amount/duration questions, prefer the first hit that actually has a number."""
        wants_number = "bao nhiêu" in question.lower() or "bao lâu" in question.lower()
        if wants_number:
            for hit in hits:
                if NUMBER.search(hit.chunk.text):
                    return hit
        return hits[0]

    @staticmethod
    def _overlap(question: str, text: str) -> float:
        wanted = {token for token in tokenize(question) if token not in STOPWORDS}
        have = set(tokenize(text))
        if not wanted:
            return 0.0
        return len(wanted & have) / len(wanted)

    @staticmethod
    def _best_sentence(text: str, question: str) -> str:
        """Prefer a sentence with a digit when the question asks for an amount or duration."""
        sentences = [part.strip() for part in SENTENCE_BREAK.split(text) if part.strip()]
        if not sentences:
            return text.strip()

        wants_number = "bao nhiêu" in question.lower() or "bao lâu" in question.lower()
        if wants_number:
            with_numbers = [sentence for sentence in sentences if NUMBER.search(sentence)]
            if with_numbers:
                return with_numbers[0]
        return max(sentences, key=len)
