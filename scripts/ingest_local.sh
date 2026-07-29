#!/usr/bin/env bash
# Ingest ./data/docs/ into the vector store via the backend container.
# Runs the pipeline as a one-shot process (not an HTTP background task)
# so a backend restart can't lose the job.
set -euo pipefail

BACKEND_CONTAINER="${BACKEND_CONTAINER:-rag-backend}"

echo "Starting local ingestion (source: /app/data/docs)..."
docker exec -e DOC_SOURCE=local "${BACKEND_CONTAINER}" \
  python -m ingestion.pipeline
