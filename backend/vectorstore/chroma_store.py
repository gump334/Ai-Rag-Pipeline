"""ChromaDB implementation — in-process (SQLite) for Mac dev, HTTP client
when CHROMA_HTTP_HOST is set (GPU compose runs chromadb as a service).
"""
import chromadb

from config import settings
from vectorstore.base import Chunk, SearchHit, VectorStore


class ChromaStore(VectorStore):
    def __init__(self) -> None:
        if settings.chroma_http_host:
            self._client = chromadb.HttpClient(
                host=settings.chroma_http_host, port=settings.chroma_http_port
            )
        else:
            self._client = chromadb.PersistentClient(path=settings.chroma_persist_dir)
        self._collection = self._client.get_or_create_collection(
            name=settings.chroma_collection,
            metadata={"hnsw:space": "cosine"},
        )

    def ping(self) -> bool:
        try:
            self._client.heartbeat()
            return True
        except Exception:
            return False

    def has(self, chunk_id: str) -> bool:
        return bool(self._collection.get(ids=[chunk_id])["ids"])

    def add(self, chunks: list[Chunk]) -> int:
        new = [c for c in chunks if not self.has(c.id)]
        if not new:
            return 0
        self._collection.add(
            ids=[c.id for c in new],
            embeddings=[c.embedding for c in new],
            documents=[c.text for c in new],
            metadatas=[
                {"doc_name": c.doc_name, "chunk_index": c.chunk_index, **c.metadata}
                for c in new
            ],
        )
        return len(new)

    def search(self, embedding: list[float], k: int) -> list[SearchHit]:
        if self.count() == 0:
            return []
        res = self._collection.query(
            query_embeddings=[embedding],
            n_results=min(k, self.count()),
            include=["documents", "metadatas", "distances"],
        )
        hits = []
        for i, cid in enumerate(res["ids"][0]):
            meta = res["metadatas"][0][i]
            # chroma cosine distance ∈ [0, 2] → similarity ∈ [0, 1]
            score = 1.0 - res["distances"][0][i] / 2.0
            hits.append(
                SearchHit(
                    chunk=Chunk(
                        id=cid,
                        text=res["documents"][0][i],
                        doc_name=meta.get("doc_name", "unknown"),
                        chunk_index=meta.get("chunk_index", 0),
                    ),
                    score=score,
                )
            )
        return hits

    def delete(self, ids: list[str]) -> int:
        if not ids:
            return 0
        self._collection.delete(ids=ids)
        return len(ids)

    def all_texts(self) -> list[Chunk]:
        res = self._collection.get(include=["documents", "metadatas"])
        return [
            Chunk(
                id=cid,
                text=res["documents"][i],
                doc_name=res["metadatas"][i].get("doc_name", "unknown"),
                chunk_index=res["metadatas"][i].get("chunk_index", 0),
            )
            for i, cid in enumerate(res["ids"])
        ]

    def count(self) -> int:
        return self._collection.count()
