"""Helpers for the judge-vs-human calibration sample."""

from __future__ import annotations

from collections.abc import Mapping, Sequence


def rule_faithfulness(
    answer: str,
    citations: Sequence[str],
    chunk_text: Mapping[str, str],
    supporting: Sequence[str],
) -> int:
    """A deterministic stand-in judge for the 1-5 faithfulness rubric.

    Used only to populate `judge_score` for the 30-item human calibration sample when no
    LLM is configured. It is replaced by the model judge when an LLM is available.
    """
    cited = [citation for citation in citations if citation in chunk_text]
    if not cited:
        return 1
    answer = answer.strip()
    if not answer or not any(answer in chunk_text[citation] for citation in cited):
        return 1
    support = set(supporting)
    if any(citation in support for citation in cited):
        return 5
    return 3
