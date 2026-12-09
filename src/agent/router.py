"""Pick a tool from the question, with the cheapest reliable signal: wording.

A real agent would let the model choose; without an LLM key this router is explicit
and testable, and the interface is where a model would plug in.
"""

from __future__ import annotations

import re

COUNT = re.compile(r"(bao nhiêu|đếm|thống kê|tổng số).*(tài liệu|chứng từ|quy định)", re.IGNORECASE)


def choose(question: str) -> str:
    if COUNT.search(question):
        return "count_facts"
    return "search_policy"
