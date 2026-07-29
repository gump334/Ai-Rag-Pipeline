"""AWS OpenSearch implementation — k-NN index (HNSW, cosine).

Auth uses IAM SigV4 from the instance role when OPENSEARCH_USE_IAM=true
(the prod default); credentials never live in .env on the AWS host.
"""
import boto3
from opensearchpy import AWSV4SignerAuth, OpenSearch, RequestsHttpConnection

from config import settings
from vectorstore.base import Chunk, SearchHit, VectorStore

EMBED_DIM = 768  # nomic-embed-text output dimension

INDEX_BODY = {
    "settings": {"index": {"knn": True}},
    "mappings": {
        "properties": {
            "embedding": {
                "type": "knn_vector",
                "dimension": EMBED_DIM,
                "method": {
                    "name": "hnsw",
                    "space_type": "cosinesimil",
                    "engine": "nmslib",
                },
            },
            "text": {"type": "text"},
            "doc_name": {"type": "keyword"},
            "chunk_index": {"type": "integer"},
        }
    },
}


class OpenSearchStore(VectorStore):
    def __init__(self) -> None:
        auth = None
        if settings.opensearch_use_iam:
            credentials = boto3.Session().get_credentials()
            auth = AWSV4SignerAuth(credentials, settings.aws_region, "es")
        self._client = OpenSearch(
            hosts=[{"host": settings.opensearch_host, "port": settings.opensearch_port}],
            http_auth=auth,
            use_ssl=True,
            verify_certs=True,
            connection_class=RequestsHttpConnection,
        )
        self._index = settings.opensearch_index
        if not self._client.indices.exists(index=self._index):
            self._client.indices.create(index=self._index, body=INDEX_BODY)

    def ping(self) -> bool:
        try:
            return self._client.ping()
        except Exception:
            return False

    def has(self, chunk_id: str) -> bool:
        return self._client.exists(index=self._index, id=chunk_id)

    def add(self, chunks: list[Chunk]) -> int:
        added = 0
        for c in chunks:
            if self.has(c.id):
                continue
            self._client.index(
                index=self._index,
                id=c.id,
                body={
                    "embedding": c.embedding,
                    "text": c.text,
                    "doc_name": c.doc_name,
                    "chunk_index": c.chunk_index,
                },
            )
            added += 1
        if added:
            self._client.indices.refresh(index=self._index)
        return added

    def search(self, embedding: list[float], k: int) -> list[SearchHit]:
        res = self._client.search(
            index=self._index,
            body={"size": k, "query": {"knn": {"embedding": {"vector": embedding, "k": k}}}},
        )
        hits = []
        for h in res["hits"]["hits"]:
            src = h["_source"]
            # OpenSearch cosinesimil score = (1 + cos) / 2, already ∈ [0, 1]
            hits.append(
                SearchHit(
                    chunk=Chunk(
                        id=h["_id"],
                        text=src["text"],
                        doc_name=src["doc_name"],
                        chunk_index=src["chunk_index"],
                    ),
                    score=h["_score"],
                )
            )
        return hits

    def delete(self, ids: list[str]) -> int:
        if not ids:
            return 0
        body = [{"delete": {"_index": self._index, "_id": i}} for i in ids]
        res = self._client.bulk(body=body)
        deleted = sum(1 for item in res["items"] if item["delete"].get("result") == "deleted")
        if deleted:
            self._client.indices.refresh(index=self._index)
        return deleted

    def all_texts(self) -> list[Chunk]:
        chunks: list[Chunk] = []
        res = self._client.search(
            index=self._index,
            body={"query": {"match_all": {}}, "_source": ["text", "doc_name", "chunk_index"]},
            scroll="2m",
            size=500,
        )
        scroll_id = res.get("_scroll_id")
        while res["hits"]["hits"]:
            for h in res["hits"]["hits"]:
                src = h["_source"]
                chunks.append(
                    Chunk(
                        id=h["_id"],
                        text=src["text"],
                        doc_name=src["doc_name"],
                        chunk_index=src["chunk_index"],
                    )
                )
            res = self._client.scroll(scroll_id=scroll_id, scroll="2m")
        if scroll_id:
            self._client.clear_scroll(scroll_id=scroll_id)
        return chunks

    def count(self) -> int:
        return self._client.count(index=self._index)["count"]
