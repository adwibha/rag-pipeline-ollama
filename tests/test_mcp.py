"""Tests for MCP tools endpoints."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio(loop_scope="session")
async def test_mcp_ingest_and_list(client: AsyncClient):
    """Test MCP ingest_document and list_documents tools."""
    # Ingest via MCP
    ingest_resp = await client.post(
        "/mcp/ingest_document",
        json={
            "text": "Terraform is an infrastructure as code tool for managing cloud resources.",
            "title": "Terraform Overview",
        },
    )
    assert ingest_resp.status_code == 200
    data = ingest_resp.json()
    assert data["title"] == "Terraform Overview"
    assert data["status"] == "ingested"
    doc_id = data["document_id"]

    # List documents
    list_resp = await client.get("/mcp/list_documents")
    assert list_resp.status_code == 200
    docs = list_resp.json()["documents"]
    assert any(d["document_id"] == doc_id for d in docs)


@pytest.mark.asyncio(loop_scope="session")
async def test_mcp_search_documents(client: AsyncClient):
    """Test MCP search_documents tool after ingestion."""
    # Ingest first
    await client.post(
        "/mcp/ingest_document",
        json={
            "text": "PostgreSQL is an advanced open-source relational database.",
            "title": "PostgreSQL Guide",
        },
    )

    # Search
    search_resp = await client.post(
        "/mcp/search_documents",
        json={"query": "relational database", "top_k": 3},
    )
    assert search_resp.status_code == 200
    results = search_resp.json()["results"]
    assert len(results) >= 1


@pytest.mark.asyncio(loop_scope="session")
async def test_mcp_list_empty_initially(client: AsyncClient):
    """Test that list_documents works even with no documents."""
    resp = await client.get("/mcp/list_documents")
    assert resp.status_code == 200
    assert "documents" in resp.json()
