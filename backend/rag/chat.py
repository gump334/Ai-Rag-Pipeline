"""RAG chat pipeline with per-session history (last 10 turns, in memory).

Flow per request: retrieve -> assemble -> stream tokens. Source metadata is
yielded first as a distinct event so the UI can render citation cards before
the answer starts streaming.
"""
from collections.abc import AsyncGenerator

from llm.ollama_client import llm_client
from rag.assembler import build_messages
from rag.retriever import retriever
from vectorstore.base import SearchHit

MAX_HISTORY_TURNS = 10  # user+assistant pairs

_sessions: dict[str, list[dict]] = {}


def clear_session(session_id: str) -> bool:
    return _sessions.pop(session_id, None) is not None


def sources_payload(hits: list[SearchHit]) -> list[dict]:
    return [
        {
            "doc_name": h.chunk.doc_name,
            "chunk_index": h.chunk.chunk_index,
            "score": round(h.score, 3),
            "excerpt": h.chunk.text[:300],
        }
        for h in hits
    ]


async def rag_chat(
    session_id: str, query: str
) -> tuple[list[SearchHit], AsyncGenerator[str, None]]:
    hits = await retriever.retrieve(query)
    history = _sessions.setdefault(session_id, [])
    messages = build_messages(query, hits, history)

    async def stream() -> AsyncGenerator[str, None]:
        answer_parts: list[str] = []
        async for token in llm_client.stream_chat(messages):
            answer_parts.append(token)
            yield token
        history.append({"role": "user", "content": query})
        history.append({"role": "assistant", "content": "".join(answer_parts)})
        del history[: -MAX_HISTORY_TURNS * 2]

    return hits, stream()
