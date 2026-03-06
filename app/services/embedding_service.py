"""
Embedding service (Ollama nomic-embed-text by default).

Exposes embed_texts (batch, for ingest) and embed_query (single, for search).
Vector dimension is 768. Swap this module for OpenAI etc. when moving to prod.
"""

from __future__ import annotations

import os

from langchain_ollama import OllamaEmbeddings


def get_embedding_model() -> OllamaEmbeddings:
    """Return a configured OllamaEmbeddings instance."""
    return OllamaEmbeddings(
        model=os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434"),
    )


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed a batch of texts and return their vector representations."""
    model = get_embedding_model()
    embeddings = await model.aembed_documents(texts)
    return embeddings


async def embed_query(text: str) -> list[float]:
    """Embed a single query text."""
    model = get_embedding_model()
    return await model.aembed_query(text)
