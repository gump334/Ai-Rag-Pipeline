"""Single source of configuration. Everything comes from env vars (A1/A2/A3).

No other module may read os.environ directly — import `settings` from here.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # LLM (chat) — ollama | vllm, both OpenAI-compatible at llm_base_url
    llm_provider: str = "ollama"
    llm_base_url: str = "http://ollama:11434/v1"
    llm_model: str = "llama3.1:8b"
    llm_num_ctx: int = 8192  # A6 — Ollama default 2048 silently truncates

    # Embeddings — always Ollama native API (A1)
    embed_base_url: str = "http://ollama:11434"
    embed_model: str = "nomic-embed-text"

    # Vector store — chroma | opensearch (A2)
    vector_store: str = "chroma"
    chroma_persist_dir: str = "/app/chroma_data"
    chroma_collection: str = "rag_docs"
    chroma_http_host: str = ""  # set → use HTTP client instead of in-process
    chroma_http_port: int = 8000

    opensearch_host: str = ""
    opensearch_port: int = 443
    opensearch_index: str = "rag-docs"
    opensearch_use_iam: bool = True
    aws_region: str = "us-east-1"

    # Document source — local | s3 (A3)
    doc_source: str = "local"
    docs_dir: str = "/app/data/docs"
    s3_bucket: str = ""
    s3_prefix: str = "docs/"

    # RAG tuning (A10 — 600/100 is deliberate)
    chunk_size_tokens: int = 600
    chunk_overlap_tokens: int = 100
    retrieval_top_k: int = 5
    retrieval_candidates: int = 10
    score_threshold: float = 0.7

    # Security (A4)
    # AUTH_ENABLED=false disables API-key auth entirely (every caller becomes
    # an anonymous admin and the audit log loses attribution). Deliberate
    # deployment choice for the AWS dev stack, 2026-07-10.
    auth_enabled: bool = True
    api_keys: str = "dev-key:admin"  # "key:role,key:role"
    jwt_secret: str = "change-me-in-prod"
    rate_limit: str = "30/minute"
    injection_mode: str = "block"  # block | flag
    audit_log_path: str = "/app/logs/audit.jsonl"

    def api_key_roles(self) -> dict[str, str]:
        pairs = [p.strip() for p in self.api_keys.split(",") if p.strip()]
        return dict(p.split(":", 1) for p in pairs)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
