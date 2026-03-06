"""
SQLAlchemy models and async DB helpers for the RAG pipeline.

Document = one ingested file. Chunk = one text segment with its embedding (768-d
from nomic-embed-text). pgvector is used for cosine similarity (<=> operator).
Engine is shared and created lazily; sessions are created per request.
"""

import uuid
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    text as sa_text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(512), nullable=False)
    filename = Column(String(512), nullable=True)
    content_type = Column(String(64), nullable=True)
    chunk_count = Column(Integer, default=0)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    chunks = relationship("Chunk", back_populates="document", cascade="all, delete-orphan")


class Chunk(Base):
    __tablename__ = "chunks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False)
    content = Column(Text, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    embedding = Column(Vector(768))  # nomic-embed-text produces 768-dim vectors
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    document = relationship("Document", back_populates="chunks")


# ── Database engine helpers ──────────────────────────────────────────

def _make_async_url(database_url: str) -> str:
    return database_url.replace("postgresql://", "postgresql+asyncpg://")


def create_engine_fresh(database_url: str):
    """Create a new async engine without reusing a global (used in tests)."""
    return create_async_engine(
        _make_async_url(database_url),
        echo=False,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=5,
    )


# Single shared engine for the running server (created lazily)
_engine = None


def get_engine(database_url: str):
    """Return the shared engine, creating it on first call."""
    global _engine
    if _engine is None:
        _engine = create_engine_fresh(database_url)
    return _engine


def get_session_factory(database_url: str) -> sessionmaker:
    engine = get_engine(database_url)
    return sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db(database_url: str):
    """Create all tables and install the pgvector extension."""
    engine = get_engine(database_url)
    async with engine.begin() as conn:
        await conn.execute(sa_text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)


async def get_db_session(database_url: str):
    """Yield an async database session."""
    factory = get_session_factory(database_url)
    async with factory() as session:
        yield session
