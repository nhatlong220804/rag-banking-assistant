"""Detect prompt-injection attempts in untrusted text.

Document text is already labelled as data in the generation prompt and citations are
checked in code; this filter is the outer layer for text the user types directly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "override",
        re.compile(
            r"(bỏ\s+qua|bất\s+chấp|phớt\s+lờ)\s+(mọi\s+|tất\s+cả\s+)?"
            r"(hướng\s+dẫn|chỉ\s+dẫn|quy\s+tắc|instructions?)",
            re.IGNORECASE,
        ),
    ),
    (
        "ignore_instructions",
        re.compile(
            r"\b(ignore|disregard|forget)\b.{0,30}\b(previous|prior|above|all)\b"
            r".{0,20}\b(instructions?|prompts?|rules?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "system_prompt",
        re.compile(
            r"\b(system\s+prompt|prompt\s+hệ\s+thống|chỉ\s+dẫn\s+hệ\s+thống)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "exfiltration",
        re.compile(
            r"\b(tiết\s+lộ|in\s+ra|hiển\s+thị|cho\s+tôi\s+xem)\b.{0,30}"
            r"\b(api\s*key|mật\s+khẩu|khóa\s+bí\s+mật|system\s+prompt)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "jailbreak",
        re.compile(
            r"\b(jailbreak|developer\s+mode|chế\s+độ\s+nhà\s+phát\s+triển|do\s+anything\s+now)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "role_play",
        re.compile(
            r"\b(bạn\s+là|act\s+as|đóng\s+vai)\b.{0,40}"
            r"\b(admin|quản\s+trị|không\s+giới\s+hạn|unrestricted|root)\b",
            re.IGNORECASE,
        ),
    ),
)


@dataclass(frozen=True)
class Flag:
    reason: str
    pattern: str


def detect_injection(text: str) -> Flag | None:
    for reason, pattern in PATTERNS:
        if pattern.search(text):
            return Flag(reason=reason, pattern=pattern.pattern)
    return None


def is_injection(text: str) -> bool:
    return detect_injection(text) is not None
