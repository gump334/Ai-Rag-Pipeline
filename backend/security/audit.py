"""Append-only audit log (A9) — one JSON line per security-relevant event.

Records: who (API key hash, never the key), what (query truncated to 200
chars), which sources were retrieved, injection flags, latency. Required for
zero-trust visibility and analytics. Never truncate or delete this file.
"""
import json
import threading
import time
from pathlib import Path

from config import settings

_lock = threading.Lock()

QUERY_TRUNCATE = 200


def log_event(
    event: str,
    key_hash: str,
    role: str,
    query: str = "",
    source_ids: list[str] | None = None,
    injection_flags: list[str] | None = None,
    latency_ms: int | None = None,
    detail: str = "",
) -> None:
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "event": event,  # chat | chat_blocked | ingest | auth_failure | session_cleared
        "key_hash": key_hash,
        "role": role,
        "query": query[:QUERY_TRUNCATE],
        "source_ids": source_ids or [],
        "injection_flags": injection_flags or [],
        "latency_ms": latency_ms,
        "detail": detail,
    }
    path = Path(settings.audit_log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock, path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
