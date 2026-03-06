"""
LLM service (Ollama llama3 by default).

Builds the RAG prompt from question + retrieved chunks, then streams or
generates the answer. Swap ChatOllama for ChatOpenAI etc. for production.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

from langchain_ollama import ChatOllama


def get_llm() -> ChatOllama:
    """Return a configured ChatOllama instance for streaming."""
    return ChatOllama(
        model=os.getenv("OLLAMA_LLM_MODEL", "llama3"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434"),
        temperature=0.3,
    )


def build_rag_prompt(question: str, context_chunks: list[dict]) -> str:
    """Build the RAG prompt with retrieved context."""
    context_parts: list[str] = []
    for i, chunk in enumerate(context_chunks, 1):
        context_parts.append(
            f"[Source {i}: {chunk['document_title']}, Chunk {chunk['chunk_index']}]\n"
            f"{chunk['content']}"
        )
    context_text = "\n\n".join(context_parts)

    return (
        "You are a helpful assistant. Answer the user's question using ONLY the "
        "provided context. If the context does not contain relevant information, "
        "say so clearly.\n\n"
        f"### Context\n{context_text}\n\n"
        f"### Question\n{question}\n\n"
        "### Answer"
    )


async def stream_llm_response(prompt: str) -> AsyncIterator[str]:
    """Stream tokens from the Ollama LLM."""
    llm = get_llm()
    async for chunk in llm.astream(prompt):
        yield chunk.content


async def generate_llm_response(prompt: str) -> str:
    """Generate a complete (non-streaming) response from the LLM."""
    llm = get_llm()
    response = await llm.ainvoke(prompt)
    return response.content
