"""
Pydantic schemas for API request/response validation and serialisation.

Covers ingest, query (sync and streaming), health, and MCP tool payloads.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ── Ingest ────────────────────────────────────────────────────────────
class IngestResponse(BaseModel):
    document_id: uuid.UUID
    title: str
    chunk_count: int
    status: str = "ingested"


# ── Query ─────────────────────────────────────────────────────────────
class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)


class SourceChunk(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    chunk_index: int
    content: str
    score: float


class QueryResponse(BaseModel):
    question: str
    answer: str
    sources: list[SourceChunk]
    cached: bool = False


# ── Health ────────────────────────────────────────────────────────────
class DependencyStatus(BaseModel):
    name: str
    status: str  # "ok" | "error"
    detail: Optional[str] = None
    latency_ms: Optional[float] = None


class HealthResponse(BaseModel):
    status: str  # "healthy" | "degraded" | "unhealthy"
    dependencies: list[DependencyStatus]
    timestamp: datetime


# ── MCP ───────────────────────────────────────────────────────────────
class MCPSearchRequest(BaseModel):
    query: str
    top_k: int = Field(default=5, ge=1, le=50)


class MCPSearchResult(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    chunk_index: int
    content: str
    score: float


class MCPSearchResponse(BaseModel):
    results: list[MCPSearchResult]


class MCPIngestRequest(BaseModel):
    text: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1, max_length=512)


class MCPListDocument(BaseModel):
    document_id: uuid.UUID
    title: str
    chunk_count: int
    created_at: datetime


class MCPListResponse(BaseModel):
    documents: list[MCPListDocument]
