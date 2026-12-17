"""Policy assistant API: retrieve, answer with citations, or route to the SQL tool."""

from __future__ import annotations

import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from src.api.stream import sse_events
from src.guardrails.injection import detect_injection
from src.guardrails.limits import MAX_QUESTION_CHARS, RateLimiter
from src.guardrails.pii import redact
from src.rag.trace import Trace, Tracer

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data" / "corpus"
DB = ROOT / "data" / "policies.db"
MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
BLOCKED = "Yêu cầu bị chặn bởi bộ lọc an toàn."

state: dict[str, object] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        from fastembed import TextEmbedding

        from src.rag.chunk import chunk_pages
        from src.rag.ingest import read_corpus
        from src.rag.retrieve import HybridIndex

        pages = read_corpus(CORPUS)
        chunks = chunk_pages(pages, strategy="heading", size=600, overlap=80)
        embedder = TextEmbedding(model_name=MODEL)
        state["index"] = HybridIndex(chunks, embedder=embedder)
        state["chunks"] = len(chunks)
        state["docs"] = len({page.doc_id for page in pages})

        from src.agent.tools import Tools
        from src.rag.llm import from_env

        state["llm_configured"] = from_env() is not None
        state["tools"] = Tools(state["index"], DB, llm=from_env())
        state["limiter"] = RateLimiter(
            limit=int(os.environ.get("RATE_LIMIT", "30")),
            window=float(os.environ.get("RATE_WINDOW_SECONDS", "60")),
        )
        trace_log = os.environ.get("TRACE_LOG") or ROOT / "logs" / "traces.jsonl"
        state["tracer"] = Tracer(trace_log)
        state["loaded"] = True
    except Exception as error:  # noqa: BLE001 - a missing corpus must not crash the app
        state["loaded"] = False
        state["error"] = str(error)
    yield


app = FastAPI(title="policy assistant", version="0.1.0", lifespan=lifespan)


class ChatRequest(BaseModel):
    question: str = Field(min_length=3, max_length=MAX_QUESTION_CHARS)


class ChatResponse(BaseModel):
    answer: str
    citations: list[str]
    tool: str
    refused: bool
    mode: str = "extractive"
    trace_id: str = ""


@app.get("/health")
def health() -> dict:
    tools = state.get("tools")
    limiter = state.get("limiter")
    cache = tools.cache_stats() if hasattr(tools, "cache_stats") else {}
    rate_limit = (
        {"limit": limiter.limit, "window_seconds": limiter.window}
        if limiter is not None
        else {}
    )
    return {
        "status": "ok" if state.get("loaded") else "degraded",
        "chunks": state.get("chunks", 0),
        "documents": state.get("docs", 0),
        "llm_configured": bool(state.get("llm_configured")),
        "cache": cache,
        "rate_limit": rate_limit,
        "error": state.get("error"),
    }


def _answer(payload: ChatRequest, request: Request) -> ChatResponse:
    tools = state.get("tools")
    if tools is None:
        raise HTTPException(status_code=503, detail="corpus_not_loaded")

    limiter = state.setdefault("limiter", RateLimiter())
    client = request.client.host if request.client else "unknown"
    if not limiter.allow(client):
        raise HTTPException(status_code=429, detail="rate_limited")

    started = time.perf_counter()
    trace_id = uuid.uuid4().hex[:16]
    original = payload.question

    def finish(response: ChatResponse, question: str, scores=None, usage=None) -> ChatResponse:
        usage = usage or {}
        tracer = state.get("tracer")
        if tracer is not None:
            tracer.write(
                Trace(
                    trace_id=trace_id,
                    question=question,
                    tool=response.tool,
                    mode=response.mode,
                    refused=response.refused,
                    citations=list(response.citations),
                    scores=[(chunk_id, float(score)) for chunk_id, score in (scores or [])],
                    latency_ms=round((time.perf_counter() - started) * 1000, 2),
                    tokens_in=usage.get("tokens_in"),
                    tokens_out=usage.get("tokens_out"),
                    cost_usd=usage.get("cost_usd"),
                )
            )
        return response

    if detect_injection(original) is not None:
        return finish(
            ChatResponse(
                trace_id=trace_id,
                answer=BLOCKED,
                citations=[],
                tool="guardrail",
                refused=True,
                mode="guardrail",
            ),
            redact(original),
        )
    question = redact(original)

    from src.agent.router import choose

    tool = choose(question)

    if tool == "count_facts":
        try:
            result = tools.count_facts("amount")
        except FileNotFoundError as error:
            raise HTTPException(status_code=503, detail="fact_database_missing") from error
        return finish(
            ChatResponse(
                trace_id=trace_id,
                answer=f"Có {result['count']} mục phí hoặc hạn mức trong bộ tài liệu.",
                citations=[],
                tool=tool,
                refused=False,
            ),
            question,
        )

    result = tools.search_policy(question)
    usage = tools.last_usage() if hasattr(tools, "last_usage") else {}
    return finish(
        ChatResponse(
            trace_id=trace_id,
            answer=result["answer"],
            citations=result["citations"],
            tool=tool,
            refused=result["refused"],
            mode=result.get("mode", "extractive"),
        ),
        question,
        scores=result.get("scores"),
        usage=usage,
    )


@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    return _answer(payload, request)


@app.post("/chat/stream")
def chat_stream(payload: ChatRequest, request: Request) -> StreamingResponse:
    response = _answer(payload, request)
    return StreamingResponse(sse_events(response), media_type="text/event-stream")
