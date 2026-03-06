"""
Retrieval service (pgvector cosine similarity).

Embeds the query, then runs a single SQL query with the <=> operator to get
the top-k nearest chunks. Returns chunk metadata and content for RAG prompt.
"""

from __future__ import annotations

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from models.database import Chunk, Document
from services.embedding_service import embed_query


async def search_similar_chunks(
    session: AsyncSession,
    query: str,
    top_k: int = 5,
) -> list[dict]:
    """Search for the most similar chunks to the query using cosine similarity."""
    query_embedding = await embed_query(query)
    embedding_str = "[" + ",".join(str(v) for v in query_embedding) + "]"

    # Use $1, $2 positional params for asyncpg, and cast via CAST() instead of ::
    # to avoid conflicts with SQLAlchemy's :param binding syntax
    sql = text("""
        SELECT
            c.id AS chunk_id,
            c.document_id,
            d.title AS document_title,
            c.chunk_index,
            c.content,
            1 - (c.embedding <=> CAST(:embedding AS vector)) AS score
        FROM chunks c
        JOIN documents d ON d.id = c.document_id
        ORDER BY c.embedding <=> CAST(:embedding AS vector)
        LIMIT :top_k
    """)

    result = await session.execute(sql, {"embedding": embedding_str, "top_k": top_k})
    rows = result.fetchall()

    return [
        {
            "chunk_id": row.chunk_id,
            "document_id": row.document_id,
            "document_title": row.document_title,
            "chunk_index": row.chunk_index,
            "content": row.content,
            "score": float(row.score) if row.score is not None else 0.0,
        }
        for row in rows
    ]
