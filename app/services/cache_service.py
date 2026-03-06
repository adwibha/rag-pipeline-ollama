"""
Redis cache for RAG query answers.

Key = rag:query:<SHA256(question)>. TTL 1 hour. Avoids re-calling the LLM for
the same question. Used by both streaming and sync query endpoints.
"""

from __future__ import annotations

import hashlib
import json
import os

import redis.asyncio as aioredis

_redis_client: aioredis.Redis | None = None
CACHE_TTL = 3600  # seconds


def get_redis_client() -> aioredis.Redis:
    """Return a shared async Redis client."""
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(
            os.getenv("REDIS_URL", "redis://localhost:6379"),
            decode_responses=True,
        )
    return _redis_client


def make_cache_key(question: str) -> str:
    """Create a SHA256 cache key from the question."""
    return f"rag:query:{hashlib.sha256(question.encode()).hexdigest()}"


async def get_cached_answer(question: str) -> dict | None:
    """Return the cached answer dict or None on cache miss."""
    client = get_redis_client()
    key = make_cache_key(question)
    raw = await client.get(key)
    if raw is None:
        return None
    return json.loads(raw)


async def set_cached_answer(question: str, answer_data: dict) -> None:
    """Store an answer dict in the cache with TTL."""
    client = get_redis_client()
    key = make_cache_key(question)
    await client.set(key, json.dumps(answer_data, default=str), ex=CACHE_TTL)


async def close_redis():
    """Gracefully close the Redis connection."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
