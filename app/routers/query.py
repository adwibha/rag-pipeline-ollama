"""
Query router.

POST /query/ streams the RAG answer as SSE. POST /query/sync returns JSON.
Both check Redis first; on miss we embed the question, search pgvector, build
a prompt from top-k chunks, call the LLM, cache the result, and return.
"""

from __future__ import annotations

import json
import os

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from models.database import get_db_session
from models.schemas import QueryRequest, QueryResponse, SourceChunk
from services.cache_service import get_cached_answer, set_cached_answer
from services.llm_service import build_rag_prompt, stream_llm_response, generate_llm_response
from services.retrieval_service import search_similar_chunks

router = APIRouter(prefix="/query", tags=["query"])


async def _get_session():
    database_url = os.getenv("DATABASE_URL", "postgresql://raguser:ragpass@localhost:5432/ragdb")
    async for s in get_db_session(database_url):
        yield s


def _format_sources(chunks: list[dict]) -> list[SourceChunk]:
    return [
        SourceChunk(
            chunk_id=c["chunk_id"],
            document_id=c["document_id"],
            document_title=c["document_title"],
            chunk_index=c["chunk_index"],
            content=c["content"],
            score=c["score"],
        )
        for c in chunks
    ]


@router.post("/")
async def query_documents(
    body: QueryRequest,
    session: AsyncSession = Depends(_get_session),
):
    """RAG query with Redis cache and optional SSE streaming."""
    # ── Cache check ──────────────────────────────────────────────────
    cached = await get_cached_answer(body.question)
    if cached is not None:
        return QueryResponse(
            question=body.question,
            answer=cached["answer"],
            sources=[SourceChunk(**s) for s in cached["sources"]],
            cached=True,
        )

    # ── Retrieval ────────────────────────────────────────────────────
    similar_chunks = await search_similar_chunks(session, body.question, body.top_k)
    sources = _format_sources(similar_chunks)
    prompt = build_rag_prompt(body.question, similar_chunks)

    # ── SSE streaming ────────────────────────────────────────────────
    async def event_stream():
        full_answer_parts: list[str] = []
        # Send sources first
        yield f"data: {json.dumps({'type': 'sources', 'sources': [s.model_dump(mode='json') for s in sources]})}\n\n"

        async for token in stream_llm_response(prompt):
            full_answer_parts.append(token)
            yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"

        full_answer = "".join(full_answer_parts)

        # Cache the result
        await set_cached_answer(
            body.question,
            {
                "answer": full_answer,
                "sources": [s.model_dump(mode="json") for s in sources],
            },
        )

        yield f"data: {json.dumps({'type': 'done', 'answer': full_answer})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/sync", response_model=QueryResponse)
async def query_documents_sync(
    body: QueryRequest,
    session: AsyncSession = Depends(_get_session),
):
    """Non-streaming RAG query (useful for testing and MCP)."""
    # ── Cache check ──────────────────────────────────────────────────
    cached = await get_cached_answer(body.question)
    if cached is not None:
        return QueryResponse(
            question=body.question,
            answer=cached["answer"],
            sources=[SourceChunk(**s) for s in cached["sources"]],
            cached=True,
        )

    # ── Retrieval + Generation ───────────────────────────────────────
    similar_chunks = await search_similar_chunks(session, body.question, body.top_k)
    sources = _format_sources(similar_chunks)
    prompt = build_rag_prompt(body.question, similar_chunks)
    answer = await generate_llm_response(prompt)

    # Cache
    await set_cached_answer(
        body.question,
        {
            "answer": answer,
            "sources": [s.model_dump(mode="json") for s in sources],
        },
    )

    return QueryResponse(
        question=body.question,
        answer=answer,
        sources=sources,
        cached=False,
    )
