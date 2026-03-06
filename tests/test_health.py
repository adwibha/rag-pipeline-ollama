"""Tests for health check endpoint."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio(loop_scope="session")
async def test_health_returns_dependencies(client: AsyncClient):
    """Test that health endpoint returns status for all dependencies."""
    response = await client.get("/health/")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "dependencies" in data
    assert "timestamp" in data

    dep_names = {d["name"] for d in data["dependencies"]}
    assert "postgresql" in dep_names
    assert "redis" in dep_names
    assert "ollama" in dep_names


@pytest.mark.asyncio(loop_scope="session")
async def test_health_postgres_ok(client: AsyncClient):
    """Test that PostgreSQL is reported as healthy."""
    response = await client.get("/health/")
    data = response.json()
    pg = next(d for d in data["dependencies"] if d["name"] == "postgresql")
    assert pg["status"] == "ok"


@pytest.mark.asyncio(loop_scope="session")
async def test_health_redis_ok(client: AsyncClient):
    """Test that Redis is reported as healthy."""
    response = await client.get("/health/")
    data = response.json()
    redis_dep = next(d for d in data["dependencies"] if d["name"] == "redis")
    assert redis_dep["status"] == "ok"
