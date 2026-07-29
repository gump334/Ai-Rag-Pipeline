"""Hybrid retrieval (A5): vector k-NN + BM25 keyword search, fused with
reciprocal rank fusion, then filtered by score threshold and cut to top-k.

The BM25 index is built lazily from all stored chunks and refreshed when the
store's chunk count changes (i.e. after an ingestion run).
"""
from rank_bm25 import BM25Okapi

from config import settings
from llm.ollama_client import llm_client
from vectorstore import get_vector_store
from vectorstore.base import Chunk, SearchHit

RRF_K = 60  # standard reciprocal-rank-fusion constant


class Retriever:
    def __init__(self) -> None:
        self._store = get_vector_store()
        self._bm25: BM25Okapi | None = None
        self._bm25_chunks: list[Chunk] = []
        self._bm25_count = -1

    def _refresh_bm25(self) -> None:
        count = self._store.count()
        if count == self._bm25_count:
            return
        self._bm25_chunks = self._store.all_texts()
        self._bm25_count = count
        if self._bm25_chunks:
            self._bm25 = BM25Okapi([c.text.lower().split() for c in self._bm25_chunks])
        else:
            self._bm25 = None

    def _bm25_top(self, query: str, k: int) -> list[Chunk]:
        if self._bm25 is None:
            return []
        scores = self._bm25.get_scores(query.lower().split())
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [self._bm25_chunks[i] for i in ranked[:k] if scores[i] > 0]

    async def retrieve(self, query: str) -> list[SearchHit]:
        self._refresh_bm25()
        candidates = settings.retrieval_candidates

        # nomic task prefix — must pair with "search_document: " used at ingestion
        embedding = await llm_client.embed(f"search_query: {query}")
        vector_hits = self._store.search(embedding, candidates)
        bm25_chunks = self._bm25_top(query, candidates)

        # reciprocal rank fusion across both result lists
        fused: dict[str, float] = {}
        by_id: dict[str, SearchHit] = {}
        for rank, hit in enumerate(vector_hits):
            fused[hit.chunk.id] = fused.get(hit.chunk.id, 0) + 1 / (RRF_K + rank + 1)
            by_id[hit.chunk.id] = hit
        for rank, chunk in enumerate(bm25_chunks):
            fused[chunk.id] = fused.get(chunk.id, 0) + 1 / (RRF_K + rank + 1)
            # keep the vector similarity score if we have it; BM25-only hits get 0
            by_id.setdefault(chunk.id, SearchHit(chunk=chunk, score=0.0))

        ranked_ids = sorted(fused, key=fused.get, reverse=True)
        results = []
        for cid in ranked_ids:
            hit = by_id[cid]
            # threshold applies to vector similarity; BM25-only hits pass on
            # exact keyword match grounds (score 0 means "keyword-matched only")
            if hit.score == 0.0 or hit.score >= settings.score_threshold:
                results.append(hit)
            if len(results) >= settings.retrieval_top_k:
                break
        return results


retriever = Retriever()
