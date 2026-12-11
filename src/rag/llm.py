"""An LLM adapter with a hard boundary.

The project has no API key, so the default client is a deterministic stub. The real
client speaks the OpenAI-compatible chat API and is selected only when both the key
and the base URL are configured. Tests exercise the interface, never the vendor.
"""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass
from typing import Protocol


class LLM(Protocol):
    def complete(self, system: str, user: str) -> str: ...


@dataclass
class OpenAICompatible:
    base_url: str
    api_key: str
    model: str
    timeout: float = 300.0

    def complete(self, system: str, user: str) -> str:
        payload = json.dumps(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0,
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
    return OpenAICompatible(base_url=base, api_key=key, model=model)
