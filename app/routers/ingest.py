"""
Document ingestion router.

POST /ingest/ accepts a single TXT or PDF file. Text is extracted (pypdf for
PDF), split into chunks (RecursiveCharacterTextSplitter), embedded via Ollama,
and stored in Postgres with pgvector. Empty files are rejected.
"""

from __future__ import annotations

import os
import uuid

from fastapi import APIRouter, Depends, File, UploadFile, HTTPException
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from sqlalchemy.ext.asyncio import AsyncSession
import io

from models.database import Chunk, Document, get_db_session
from models.schemas import IngestResponse
from services.embedding_service import embed_texts

router = APIRouter(prefix="/ingest", tags=["ingest"])

# ~512 tokens ≈ ~2048 chars (rough 1 token ≈ 4 chars)
CHUNK_SIZE = 2048
CHUNK_OVERLAP = 200  # ~50 tokens


def _extract_text_from_pdf(content: bytes) -> str:
    reader = PdfReader(io.BytesIO(content))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages)


def _chunk_text(text: str) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    return splitter.split_text(text)


async def _get_session():
    database_url = os.getenv("DATABASE_URL", "postgresql://raguser:ragpass@localhost:5432/ragdb")
    async for s in get_db_session(database_url):
        yield s


@router.post("/", response_model=IngestResponse)
async def ingest_document(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(_get_session),
):
    """Ingest a TXT or PDF file: chunk, embed, and store in pgvector."""
    if file.content_type not in (
        "text/plain",
        "application/pdf",
        "application/octet-stream",
    ):
        raise HTTPException(status_code=400, detail=f"Unsupported content type: {file.content_type}")

    raw_bytes = await file.read()

    if file.filename and file.filename.lower().endswith(".pdf"):
        text = _extract_text_from_pdf(raw_bytes)
    else:
        text = raw_bytes.decode("utf-8", errors="replace")

    if not text.strip():
        raise HTTPException(status_code=400, detail="Document contains no extractable text")

    chunks = _chunk_text(text)
    embeddings = await embed_texts(chunks)

    doc = Document(
        id=uuid.uuid4(),
        title=file.filename or "untitled",
        filename=file.filename,
        content_type=file.content_type,
        chunk_count=len(chunks),
    )
    session.add(doc)

    for idx, (chunk_text, embedding) in enumerate(zip(chunks, embeddings)):
        chunk = Chunk(
            id=uuid.uuid4(),
            document_id=doc.id,
            content=chunk_text,
            chunk_index=idx,
            embedding=embedding,
        )
        session.add(chunk)

    await session.commit()

    return IngestResponse(
        document_id=doc.id,
        title=doc.title,
        chunk_count=doc.chunk_count,
        status="ingested",
    )
