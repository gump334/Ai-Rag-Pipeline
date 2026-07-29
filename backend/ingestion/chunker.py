"""Chunking — 600 tokens per chunk, 100 token overlap (A10, deliberate).

Token counts are approximated at 4 chars/token, standard for English prose;
langchain's RecursiveCharacterTextSplitter keeps paragraph/sentence boundaries.
"""
import hashlib

from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import settings
from vectorstore.base import Chunk

CHARS_PER_TOKEN = 4


def chunk_document(doc_name: str, text: str) -> list[Chunk]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size_tokens * CHARS_PER_TOKEN,
        chunk_overlap=settings.chunk_overlap_tokens * CHARS_PER_TOKEN,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = []
    for i, piece in enumerate(splitter.split_text(text)):
        piece = piece.strip()
        if not piece:
            continue
        # content-hash ID makes re-ingestion idempotent (A8)
        chunk_id = hashlib.sha256(f"{doc_name}::{piece}".encode()).hexdigest()
        chunks.append(Chunk(id=chunk_id, text=piece, doc_name=doc_name, chunk_index=i))
    return chunks
