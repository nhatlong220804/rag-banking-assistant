"""Mask personal data before text reaches a model or a log."""

from __future__ import annotations

import re

EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
CARD = re.compile(r"(?<!\d)(?:\d{4}[ -]?){3}\d{4}(?!\d)")
PHONE = re.compile(r"(?<![\d+])(?:\+84|0)(?:[ .-]?\d){9}(?!\d)")
ID = re.compile(r"(?<!\d)\d{9}(?:\d{3})?(?!\d)")


def redact(text: str) -> str:
    text = EMAIL.sub("[EMAIL]", text)
    text = CARD.sub("[CARD]", text)
    text = PHONE.sub("[PHONE]", text)
    text = ID.sub("[ID]", text)
    return text


def contains_pii(text: str) -> bool:
    return redact(text) != text
