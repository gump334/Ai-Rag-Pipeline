#!/usr/bin/env bash
# Ingest documents from the configured S3 bucket (S3_BUCKET/S3_PREFIX in .env).
set -euo pipefail

BACKEND_CONTAINER="${BACKEND_CONTAINER:-rag-backend}"

echo "Starting S3 ingestion..."
docker exec -e DOC_SOURCE=s3 "${BACKEND_CONTAINER}" \
  python -m ingestion.pipeline
