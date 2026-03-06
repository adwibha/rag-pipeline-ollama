"""
Application entry point.

Mounts ingest, query, health, and MCP routers. On startup we create DB tables
and enable the pgvector extension. On shutdown we close the Redis connection.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from models.database import init_db
from services.cache_service import close_redis
from routers import health, ingest, mcp, query


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create tables and pgvector extension on startup; close Redis on shutdown."""
    database_url = os.getenv(
        "DATABASE_URL", "postgresql://raguser:ragpass@localhost:5432/ragdb"
    )
    await init_db(database_url)
    yield
    await close_redis()


app = FastAPI(
    title="RAG Pipeline Local",
    description=(
        "A local Retrieval-Augmented Generation pipeline using FastAPI, "
        "pgvector, Redis caching, and Ollama for embeddings and LLM inference."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(ingest.router)
app.include_router(query.router)
app.include_router(health.router)
app.include_router(mcp.router)


@app.get("/")
async def root():
    return {
        "service": "rag-pipeline-local",
        "version": "1.0.0",
        "docs": "/docs",
    }
