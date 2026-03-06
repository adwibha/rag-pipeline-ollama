"""
Health check router.

GET /health/ runs a quick check against Postgres (SELECT 1), Redis (PING),
and Ollama (GET /api/tags). Returns overall healthy/degraded/unhealthy and
per-dependency status with latency.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter
from sqlalchemy import text as sa_text

from models.database import get_engine
from models.schemas import DependencyStatus, HealthResponse
from services.cache_service import get_redis_client

router = APIRouter(prefix="/health", tags=["health"])


async def _check_postgres() -> DependencyStatus:
    try:
        start = time.monotonic()
        database_url = os.getenv(
            "DATABASE_URL", "postgresql://raguser:ragpass@localhost:5432/ragdb"
        )
        engine = get_engine(database_url)
        async with engine.connect() as conn:
            await conn.execute(sa_text("SELECT 1"))
        latency = (time.monotonic() - start) * 1000
        return DependencyStatus(name="postgresql", status="ok", latency_ms=round(latency, 2))
    except Exception as exc:
        return DependencyStatus(name="postgresql", status="error", detail=str(exc))


async def _check_redis() -> DependencyStatus:
    try:
        start = time.monotonic()
        client = get_redis_client()
        await client.ping()
        latency = (time.monotonic() - start) * 1000
        return DependencyStatus(name="redis", status="ok", latency_ms=round(latency, 2))
    except Exception as exc:
        return DependencyStatus(name="redis", status="error", detail=str(exc))


async def _check_ollama() -> DependencyStatus:
    try:
        start = time.monotonic()
        base_url = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434")
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{base_url}/api/tags")
            resp.raise_for_status()
        latency = (time.monotonic() - start) * 1000
        return DependencyStatus(name="ollama", status="ok", latency_ms=round(latency, 2))
    except Exception as exc:
        return DependencyStatus(name="ollama", status="error", detail=str(exc))


@router.get("/", response_model=HealthResponse)
async def health_check():
    """Return the health status of all dependencies."""
    deps = [
        await _check_postgres(),
        await _check_redis(),
        await _check_ollama(),
    ]

    all_ok = all(d.status == "ok" for d in deps)
    any_ok = any(d.status == "ok" for d in deps)

    if all_ok:
        overall = "healthy"
    elif any_ok:
        overall = "degraded"
    else:
        overall = "unhealthy"

    return HealthResponse(
        status=overall,
        dependencies=deps,
        timestamp=datetime.now(timezone.utc),
    )
