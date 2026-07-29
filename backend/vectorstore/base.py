"""Abstract vector store (A2). All vector operations go through this interface;
no module outside vectorstore/ may import chromadb or opensearch-py.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class Chunk:
    id: str                # sha256(doc_name + text) — makes ingestion idempotent (A8)
    text: str
    doc_name: str
    chunk_index: int
    embedding: list[float] | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class SearchHit:
    chunk: Chunk
    score: float           # cosine similarity, normalized to [0, 1]


class VectorStore(ABC):
    @abstractmethod
    def ping(self) -> bool: ...

    @abstractmethod
    def has(self, chunk_id: str) -> bool: ...

    @abstractmethod
    def add(self, chunks: list[Chunk]) -> int:
        """Store chunks (with embeddings). Returns number actually added
        after skipping IDs that already exist."""

    @abstractmethod
    def search(self, embedding: list[float], k: int) -> list[SearchHit]: ...

    @abstractmethod
    def delete(self, ids: list[str]) -> int:
        """Remove chunks by ID. Returns the number deleted. Used by the
        pipeline's reconcile step to purge chunks of deleted/re-chunked docs."""

    @abstractmethod
    def all_texts(self) -> list[Chunk]:
        """All stored chunks without embeddings — used to build the BM25 index."""

    @abstractmethod
    def count(self) -> int: ...
