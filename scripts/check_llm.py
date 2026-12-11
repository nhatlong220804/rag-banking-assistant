"""Check that an LLM endpoint is configured and answering.

Usage:
    python scripts/check_llm.py

Reads LLM_BASE_URL, LLM_API_KEY, LLM_MODEL from the environment. Never prints the
key. Exits non-zero when the endpoint is missing or does not answer.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag.llm import from_env  # noqa: E402


def main() -> None:
    client = from_env()
    if client is None:
        print("Not configured. Set all three: LLM_BASE_URL, LLM_API_KEY, LLM_MODEL")
        print("Example (PowerShell, this session only):")
        print('  $env:LLM_BASE_URL="https://api.groq.com/openai/v1"')
        print('  $env:LLM_MODEL="llama-3.3-70b-versatile"')
        print('  $env:LLM_API_KEY="..."')
        raise SystemExit(1)

    print(f"base_url: {client.base_url}")
    print(f"model:    {client.model}")
    print(f"api_key:  set ({len(os.environ.get('LLM_API_KEY', ''))} chars, not printed)")

    try:
        reply = client.complete("Bạn là máy kiểm tra kết nối.", "Trả lời đúng một từ: OK")
    except Exception as error:  # noqa: BLE001 - the point is to report any failure plainly
        print(f"FAILED: {type(error).__name__}: {error}")
        raise SystemExit(2) from error

    print(f"reply:    {reply.strip()[:120]}")
    print("ok")


if __name__ == "__main__":
    main()
