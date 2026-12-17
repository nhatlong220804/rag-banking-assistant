"""An LLM adapter with a hard boundary.

The project has no API key, so the default client is a deterministic stub. The real
client speaks the OpenAI-compatible chat API and is selected only when both the key
and the base URL are configured. Tests exercise the interface, never the vendor.
"""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol


class LLM(Protocol):
    def complete(self, system: str, user: str) -> str: ...


def estimate_cost(tokens_in: int, tokens_out: int) -> float | None:
    """Cost in USD when both per-million token prices are configured, else None."""
    price_in = os.environ.get("LLM_PRICE_IN_PER_1M")
    price_out = os.environ.get("LLM_PRICE_OUT_PER_1M")
    if price_in is None or price_out is None:
        return None
    return (
        tokens_in / 1_000_000 * float(price_in)
        + tokens_out / 1_000_000 * float(price_out)
    )


@dataclass
class OpenAICompatible:
    base_url: str
    api_key: str
    model: str
    timeout: float = 300.0
    max_tokens: int = 512
    last_tokens_in: int | None = field(default=None, init=False)
    last_tokens_out: int | None = field(default=None, init=False)

    def complete(self, system: str, user: str) -> str:
        payload = json.dumps(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0,
                "max_tokens": self.max_tokens,
            }
        ).encode("utf-8")

        request = urllib.request.Request(
            f"{self.base_url.rstrip('/')}/chat/completions",
            data=payload,
            headers={
                "content-type": "application/json",
                "authorization": f"Bearer {self.api_key}",
            },
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        usage = body.get("usage") or {}
        self.last_tokens_in = usage.get("prompt_tokens")
        self.last_tokens_out = usage.get("completion_tokens")
        return body["choices"][0]["message"]["content"]


class StubLLM:
    """Deterministic stand-in: echoes the first citation it is given."""

    def __init__(self, reply: str | None = None) -> None:
        self.reply = reply
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        if self.reply is not None:
            return self.reply
        return "Không đủ thông tin trong tài liệu."


def from_env() -> LLM | None:
    """Return a real client only when the environment is fully configured."""
    key = os.environ.get("LLM_API_KEY")
    base = os.environ.get("LLM_BASE_URL")
    model = os.environ.get("LLM_MODEL")
    if not (key and base and model):
        return None
    raw_max = os.environ.get("LLM_MAX_TOKENS", "").strip()
    max_tokens = int(raw_max) if raw_max else 512
    return OpenAICompatible(base_url=base, api_key=key, model=model, max_tokens=max_tokens)
