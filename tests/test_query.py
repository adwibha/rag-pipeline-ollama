"""Tests for query endpoint (sync, streaming, and cache hit/miss)."""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio(loop_scope="session")
async def test_query_sync_with_ingested_data(client: AsyncClient):
    """Test sync query after ingesting a document."""
    # First ingest a document
    content = b"Kubernetes is a container orchestration platform for deploying microservices."
    files = {"file": ("k8s-doc.txt", content, "text/plain")}
    ingest_resp = await client.post("/ingest/", files=files)
    assert ingest_resp.status_code == 200

    # Unique question per run so we always get cache miss (Redis may have state from prior runs)
    question = f"What is Kubernetes? [{uuid.uuid4().hex}]"
    query_resp = await client.post(
        "/query/sync",
        json={"question": question, "top_k": 3},
    )
    assert query_resp.status_code == 200
    data = query_resp.json()
    assert "answer" in data
    assert "sources" in data
    assert data["cached"] is False


@pytest.mark.asyncio(loop_scope="session")
async def test_query_cache_hit(client: AsyncClient):
    """Test that a second identical query returns a cached result."""
    # Ingest
    content = b"Redis is an in-memory data store used for caching."
    files = {"file": ("redis-doc.txt", content, "text/plain")}
    await client.post("/ingest/", files=files)

    # Unique question per run; we'll ask it twice to assert cache miss then cache hit
    question = f"What is Redis used for? [{uuid.uuid4().hex}]"
    # First query — cache miss
    resp1 = await client.post("/query/sync", json={"question": question, "top_k": 3})
    assert resp1.status_code == 200
    assert resp1.json()["cached"] is False

    # Second query — cache hit
    resp2 = await client.post("/query/sync", json={"question": question, "top_k": 3})
    assert resp2.status_code == 200
    assert resp2.json()["cached"] is True


@pytest.mark.asyncio(loop_scope="session")
async def test_query_streaming_endpoint(client: AsyncClient):
    """Test that the streaming endpoint returns SSE or JSON (cache hit)."""
    content = b"Docker containers package applications with their dependencies."
    files = {"file": ("docker-doc.txt", content, "text/plain")}
    await client.post("/ingest/", files=files)

    # Use a unique question to avoid cache from other tests
    response = await client.post(
        "/query/",
        json={"question": "What are Docker containers? Explain briefly.", "top_k": 3},
    )
    assert response.status_code == 200
    content_type = response.headers.get("content-type", "")
    assert "text/event-stream" in content_type or "application/json" in content_type
    if "application/json" in content_type:
        data = response.json()
        assert "answer" in data
