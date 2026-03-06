"""
MCP (Model Context Protocol) router.

Exposes three tools for AI agents: search_documents (semantic search),
ingest_document (raw text + title), list_documents (all docs). Same storage
and embedding pipeline as the main ingest/query endpoints.
"""

from __future__ import annotations

import os
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.database import Chunk, Document, get_db_session
from models.schemas import (
    IngestResponse,
    MCPIngestRequest,
    MCPListDocument,
    MCPListResponse,
    MCPSearchRequest,
    MCPSearchResponse,
    MCPSearchResult,
)
from services.retrieval_service import search_similar_chunks
from services.embedding_service import embed_texts
from langchain_text_splitters import RecursiveCharacterTextSplitter

router = APIRouter(prefix="/mcp", tags=["mcp"])

CHUNK_SIZE = 2048
CHUNK_OVERLAP = 200


async def _get_session():
    database_url = os.getenv("DATABASE_URL", "postgresql://raguser:ragpass@localhost:5432/ragdb")
    async for s in get_db_session(database_url):
        yield s


@router.post("/search_documents", response_model=MCPSearchResponse)
async def search_documents(
    body: MCPSearchRequest,
    session: AsyncSession = Depends(_get_session),
):
    """Return the top-k chunks most similar to the query (semantic search)."""
    chunks = await search_similar_chunks(session, body.query, body.top_k)
    results = [
        MCPSearchResult(
            chunk_id=c["chunk_id"],
            document_id=c["document_id"],
            document_title=c["document_title"],
            chunk_index=c["chunk_index"],
            content=c["content"],
            score=c["score"],
        )
        for c in chunks
    ]
    return MCPSearchResponse(results=results)


@router.post("/ingest_document", response_model=IngestResponse)
async def ingest_raw_text(
    body: MCPIngestRequest,
    session: AsyncSession = Depends(_get_session),
):
    """Ingest raw text under a title; chunk, embed, and store like file ingest."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_text(body.text)
    embeddings = await embed_texts(chunks)

    doc = Document(
        id=uuid.uuid4(),
        title=body.title,
        filename=None,
        content_type="text/plain",
        chunk_count=len(chunks),
    )
    session.add(doc)

    for idx, (chunk_text, embedding) in enumerate(zip(chunks, embeddings)):
        chunk_obj = Chunk(
            id=uuid.uuid4(),
            document_id=doc.id,
            content=chunk_text,
            chunk_index=idx,
            embedding=embedding,
        )
        session.add(chunk_obj)

    await session.commit()

    return IngestResponse(
        document_id=doc.id,
        title=doc.title,
        chunk_count=doc.chunk_count,
        status="ingested",
    )


@router.get("/list_documents", response_model=MCPListResponse)
async def list_documents(
    session: AsyncSession = Depends(_get_session),
):
    """Return all ingested documents (id, title, chunk_count, created_at)."""
    result = await session.execute(select(Document).order_by(Document.created_at.desc()))
    docs = result.scalars().all()
    return MCPListResponse(
        documents=[
            MCPListDocument(
                document_id=d.id,
                title=d.title,
                chunk_count=d.chunk_count,
                created_at=d.created_at,
            )
            for d in docs
        ]
    )
