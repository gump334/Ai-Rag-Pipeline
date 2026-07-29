#!/usr/bin/env bash
# Trigger an immediate ingestion run via the API — use after uploading docs
# to S3 when you can't wait for the timer. Idempotent, safe to run anytime.
set -euo pipefail

INGEST_URL="${INGEST_URL:-http://localhost:8000/ingest}"

curl -fsS -X POST "${INGEST_URL}"
echo
