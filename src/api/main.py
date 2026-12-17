"""Policy assistant API: retrieve, answer with citations, or route to the SQL tool."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from src.guardrails.injection import detect_injection
from src.guardrails.limits import MAX_QUESTION_CHARS, RateLimiter
from src.guardrails.pii import redact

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
        state["limiter"] = RateLimiter()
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


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok" if state.get("loaded") else "degraded",
        "chunks": state.get("chunks", 0),
        "documents": state.get("docs", 0),
        "llm_configured": bool(state.get("llm_configured")),
        "error": state.get("error"),
    }


@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    tools = state.get("tools")
    if tools is None:
        raise HTTPException(status_code=503, detail="corpus_not_loaded")

    limiter = state.setdefault("limiter", RateLimiter())
    client = request.client.host if request.client else "unknown"
    if not limiter.allow(client):
        raise HTTPException(status_code=429, detail="rate_limited")

    question = payload.question
    if detect_injection(question) is not None:
        return ChatResponse(
            answer=BLOCKED,
            citations=[],
            tool="guardrail",
            refused=True,
            mode="guardrail",
        )
    question = redact(question)

    from src.agent.router import choose

    tool = choose(question)

    if tool == "count_facts":
        result = tools.count_facts("amount")
        return ChatResponse(
            answer=f"Có {result['count']} mục phí hoặc hạn mức trong bộ tài liệu.",
            citations=[],
            tool=tool,
            refused=False,
        )

    result = tools.search_policy(question)
    return ChatResponse(
        answer=result["answer"],
        citations=result["citations"],
        tool=tool,
        refused=result["refused"],
        mode=result.get("mode", "extractive"),
    )
