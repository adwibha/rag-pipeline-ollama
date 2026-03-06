"""
Pytest fixtures and config for RAG pipeline integration tests.

Tests run inside the app container (make test) and hit the real API with real
Postgres and Redis. We use a session-scoped event loop and client so the
shared DB/Redis connections stay on one loop and avoid asyncpg "different loop" errors.
"""

from __future__ import annotations

import os
import sys

import pytest
from httpx import ASGITransport, AsyncClient

# So we can import app.main from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

from main import app  # noqa: E402


def pytest_collection_modifyitems(items):
    """Force all async tests to use one event loop (session scope) so DB/Redis work."""
    import inspect
    try:
        from pytest_asyncio import is_async_test
        session_scope = pytest.mark.asyncio(loop_scope="session")
        for item in items:
            # Mark both asyncio and anyio async tests so they share one loop
            if is_async_test(item) or (hasattr(item, "obj") and inspect.iscoroutinefunction(item.obj)):
                item.add_marker(session_scope, append=True)
    except Exception:
        pass


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session")
async def client():
    """Session-scoped async test client so all tests share one event loop."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
