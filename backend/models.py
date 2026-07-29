"""API request/response schemas."""
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    session_id: str = Field(default="default", max_length=64)


class SourceRef(BaseModel):
    doc_name: str
    chunk_index: int
    score: float
    excerpt: str


class HealthResponse(BaseModel):
    status: str
    llm: bool
    vector_store: bool
    chunks_indexed: int


class IngestResponse(BaseModel):
    detail: str
