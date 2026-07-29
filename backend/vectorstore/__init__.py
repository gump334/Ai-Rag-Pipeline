from config import settings
from vectorstore.base import VectorStore


def get_vector_store() -> VectorStore:
    """Factory — selects implementation via VECTOR_STORE env var (A2)."""
    if settings.vector_store == "opensearch":
        from vectorstore.opensearch_store import OpenSearchStore

        return OpenSearchStore()
    from vectorstore.chroma_store import ChromaStore

    return ChromaStore()
