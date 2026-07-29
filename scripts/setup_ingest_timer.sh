#!/usr/bin/env bash
# Install a systemd timer that re-ingests the S3 docs bucket on an interval.
# Ingestion is idempotent (A8 — content-hash chunk IDs), so runs that find
# nothing new are effectively free. Run as root on the docker host.
set -euo pipefail

INTERVAL="${INTERVAL:-15min}"
INGEST_URL="${INGEST_URL:-http://localhost:8000/ingest}"

cat >/etc/systemd/system/rag-ingest.service <<EOF
[Unit]
Description=RAG assistant - ingest new docs from S3
After=docker.service

[Service]
Type=oneshot
ExecStart=/usr/bin/curl -fsS -X POST ${INGEST_URL}
EOF

cat >/etc/systemd/system/rag-ingest.timer <<EOF
[Unit]
Description=RAG assistant - periodic S3 ingestion

[Timer]
OnBootSec=5min
OnUnitActiveSec=${INTERVAL}

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now rag-ingest.timer
systemctl list-timers 'rag-ingest*' --no-pager
