"""Embedding step — nomic-embed-text via Ollama's native API (A1).

Sync wrapper because the ingestion pipeline runs as a one-shot CLI process,
not inside the FastAPI event loop.
"""
import httpx

from config import settings
from vectorstore.base import Chunk


def embed_chunks(chunks: list[Chunk]) -> list[Chunk]:
    with httpx.Client(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
        for chunk in chunks:
            r = client.post(
                f"{settings.embed_base_url}/api/embeddings",
                # nomic-embed-text is trained with task prefixes; documents
                # must use "search_document: " (queries use "search_query: ")
                json={"model": settings.embed_model, "prompt": f"search_document: {chunk.text}"},
            )
            r.raise_for_status()
            chunk.embedding = r.json()["embedding"]
    return chunks
