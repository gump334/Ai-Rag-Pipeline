"""Local RAG Assistant — FastAPI backend.

Routes:
  GET    /health           liveness: LLM + vector store connectivity (open)
  GET    /ready            readiness: process up (open)
  GET    /metrics          Prometheus metrics (open)
  POST   /chat             RAG chat, SSE streaming        (reader+)
  DELETE /chat/{session}   clear session history          (reader+)
  POST   /ingest           trigger ingestion subprocess   (engineer+)

Security (A4): auth + RBAC dependencies on every protected route, prompt
injection screening before any LLM call, every event audit-logged (A9),
rate limiting per client.
"""
import json
import subprocess
import sys
import time
from contextlib import asynccontextmanager

import structlog
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from prometheus_fastapi_instrumentator import Instrumentator
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from config import settings
from llm.ollama_client import llm_client
from models import ChatRequest, HealthResponse, IngestResponse
from rag import chat as rag_chat_module
from rag.chat import clear_session, rag_chat, sources_payload
from security import audit
from security.auth import Principal
from security.rbac import require_role
from security.sanitizer import scan

structlog.configure(processors=[structlog.processors.TimeStamper(fmt="iso"), structlog.processors.JSONRenderer()])
log = structlog.get_logger()

limiter = Limiter(key_func=get_remote_address, default_limits=[settings.rate_limit])


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("startup", llm_provider=settings.llm_provider, vector_store=settings.vector_store)
    yield
    await llm_client.close()


app = FastAPI(title="Local RAG Assistant", version="1.0.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


@app.get("/ready")
async def ready() -> dict:
    return {"status": "ready"}


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    from rag.retriever import retriever

    llm_ok = await llm_client.ping()
    store = retriever._store
    store_ok = store.ping()
    return HealthResponse(
        status="ok" if llm_ok and store_ok else "degraded",
        llm=llm_ok,
        vector_store=store_ok,
        chunks_indexed=store.count() if store_ok else 0,
    )


@app.post("/chat")
@limiter.limit(settings.rate_limit)
async def chat(
    request: Request,
    body: ChatRequest,
    principal: Principal = Depends(require_role("reader")),
) -> StreamingResponse:
    started = time.time()
    suspicious, flags = scan(body.query)
    if suspicious and settings.injection_mode == "block":
        audit.log_event(
            "chat_blocked", principal.key_hash, principal.role,
            query=body.query, injection_flags=flags,
        )
        raise HTTPException(status_code=400, detail="Query rejected by security screening")

    hits, token_stream = await rag_chat(body.session_id, body.query)

    async def sse():
        completed = False
        try:
            # sources first so the UI can render citation cards immediately
            yield f"event: sources\ndata: {json.dumps(sources_payload(hits))}\n\n"
            async for token in token_stream:
                yield f"data: {json.dumps({'token': token})}\n\n"
            yield "event: done\ndata: {}\n\n"
            completed = True
        finally:
            # audit even when the client disconnects mid-stream (A9)
            audit.log_event(
                "chat" if completed else "chat_aborted",
                principal.key_hash, principal.role,
                query=body.query,
                source_ids=[f"{h.chunk.doc_name}#{h.chunk.chunk_index}" for h in hits],
                injection_flags=flags,
                latency_ms=int((time.time() - started) * 1000),
            )

    return StreamingResponse(sse(), media_type="text/event-stream")


@app.delete("/chat/{session_id}")
async def delete_session(
    session_id: str,
    principal: Principal = Depends(require_role("reader")),
) -> dict:
    existed = clear_session(session_id)
    audit.log_event("session_cleared", principal.key_hash, principal.role, detail=session_id)
    return {"cleared": existed}


@app.get("/source/{doc_name}")
async def get_source_document(
    doc_name: str,
    principal: Principal = Depends(require_role("reader")),
):
    """Serve the original source document so citations can link to it."""
    from pathlib import Path

    from fastapi.responses import FileResponse, RedirectResponse

    safe_name = Path(doc_name).name  # strip any path components
    media_types = {
        ".pdf": "application/pdf",
        ".md": "text/plain; charset=utf-8",
        ".txt": "text/plain; charset=utf-8",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
    media = media_types.get(Path(safe_name).suffix.lower(), "application/octet-stream")

    if settings.doc_source == "s3":
        import boto3

        s3 = boto3.client("s3", region_name=settings.aws_region)
        url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.s3_bucket, "Key": f"{settings.s3_prefix}{safe_name}"},
            ExpiresIn=300,
        )
        return RedirectResponse(url)

    for path in Path(settings.docs_dir).rglob(safe_name):
        if path.is_file():
            return FileResponse(
                path, media_type=media,
                headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
            )
    raise HTTPException(status_code=404, detail="Document not found")


@app.post("/ingest", response_model=IngestResponse)
async def ingest(
    principal: Principal = Depends(require_role("engineer")),
) -> IngestResponse:
    # detached subprocess, not BackgroundTasks — survives worker recycling;
    # for large corpora prefer scripts/ingest_*.sh directly
    subprocess.Popen(
        [sys.executable, "-m", "ingestion.pipeline"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    audit.log_event("ingest", principal.key_hash, principal.role)
    return IngestResponse(detail="Ingestion started; check store count via /health")
