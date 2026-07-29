"""LLM client for local inference only (A1).

Chat goes through the OpenAI-compatible /v1/chat/completions endpoint, which
both Ollama and vLLM expose — LLM_PROVIDER/LLM_BASE_URL select the server.
Embeddings always use Ollama's native /api/embeddings (vLLM doesn't serve
nomic-embed-text).
"""
import json
from collections.abc import AsyncGenerator

import httpx

from config import settings


class LLMClient:
    def __init__(self) -> None:
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0))

    async def close(self) -> None:
        await self._client.aclose()

    # ── health ────────────────────────────────────────────────────
    async def ping(self) -> bool:
        try:
            r = await self._client.get(f"{settings.llm_base_url}/models")
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    # ── embeddings (Ollama native) ───────────────────────────────
    async def embed(self, text: str) -> list[float]:
        r = await self._client.post(
            f"{settings.embed_base_url}/api/embeddings",
            json={"model": settings.embed_model, "prompt": text},
        )
        r.raise_for_status()
        return r.json()["embedding"]

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [await self.embed(t) for t in texts]

    # ── chat ─────────────────────────────────────────────────────
    def _chat_payload(self, messages: list[dict], stream: bool) -> dict:
        payload: dict = {
            "model": settings.llm_model,
            "messages": messages,
            "stream": stream,
            "temperature": 0.2,
        }
        if settings.llm_provider == "ollama":
            # A6 — without this Ollama truncates RAG context at 2048 tokens
            payload["options"] = {"num_ctx": settings.llm_num_ctx}
        return payload

    async def chat(self, messages: list[dict]) -> str:
        r = await self._client.post(
            f"{settings.llm_base_url}/chat/completions",
            json=self._chat_payload(messages, stream=False),
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]

    async def stream_chat(self, messages: list[dict]) -> AsyncGenerator[str, None]:
        async with self._client.stream(
            "POST",
            f"{settings.llm_base_url}/chat/completions",
            json=self._chat_payload(messages, stream=True),
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data = line[len("data: "):]
                if data.strip() == "[DONE]":
                    break
                chunk = json.loads(data)
                delta = chunk["choices"][0].get("delta", {})
                token = delta.get("content")
                if token:
                    yield token


llm_client = LLMClient()
