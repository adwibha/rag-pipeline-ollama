"""Tests for document ingestion endpoint."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio(loop_scope="session")
async def test_ingest_txt_file(client: AsyncClient):
    """Test ingesting a plain text file."""
    content = b"This is a test document about cloud computing and infrastructure."
    files = {"file": ("test-doc.txt", content, "text/plain")}
    response = await client.post("/ingest/", files=files)
    assert response.status_code == 200
    data = response.json()
    assert "document_id" in data
    assert data["status"] == "ingested"
    assert data["chunk_count"] >= 1
    assert data["title"] == "test-doc.txt"


@pytest.mark.asyncio(loop_scope="session")
async def test_ingest_empty_file_rejected(client: AsyncClient):
    """Test that empty files are rejected."""
    files = {"file": ("empty.txt", b"", "text/plain")}
    response = await client.post("/ingest/", files=files)
    assert response.status_code == 400


@pytest.mark.asyncio(loop_scope="session")
async def test_ingest_large_text_creates_multiple_chunks(client: AsyncClient):
    """Test that a large text file is split into multiple chunks."""
    # Create text larger than chunk size (~2048 chars)
    content = ("This is a paragraph about DevOps practices. " * 100).encode()
    files = {"file": ("large-doc.txt", content, "text/plain")}
    response = await client.post("/ingest/", files=files)
    assert response.status_code == 200
    data = response.json()
    assert data["chunk_count"] >= 2
