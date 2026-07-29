#!/usr/bin/env bash
# Pull the chat + embedding models into the running Ollama container.
set -euo pipefail

CHAT_MODEL="${LLM_MODEL:-llama3.1:8b}"
EMBED_MODEL="${EMBED_MODEL:-nomic-embed-text}"
OLLAMA_CONTAINER="${OLLAMA_CONTAINER:-rag-ollama}"

echo "Pulling chat model: ${CHAT_MODEL}"
docker exec "${OLLAMA_CONTAINER}" ollama pull "${CHAT_MODEL}"

echo "Pulling embedding model: ${EMBED_MODEL}"
docker exec "${OLLAMA_CONTAINER}" ollama pull "${EMBED_MODEL}"

echo "Models available:"
docker exec "${OLLAMA_CONTAINER}" ollama list
