"""Authentication (A4) — X-API-Key on every protected route.

Keys map to roles via the API_KEYS env var ("key:role,key:role").
401 = no key presented, 403 = key not recognized. Constant-time comparison
prevents timing attacks on key values.
"""
import hashlib
import hmac
from dataclasses import dataclass

from fastapi import Header, HTTPException

from config import settings


@dataclass
class Principal:
    key_hash: str  # sha256 of the API key — safe to log (audit), key itself never logged
    role: str


async def authenticate(x_api_key: str | None = Header(default=None)) -> Principal:
    if not settings.auth_enabled:
        return Principal(key_hash="auth-disabled", role="admin")
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key header")
    for key, role in settings.api_key_roles().items():
        if hmac.compare_digest(x_api_key, key):
            return Principal(
                key_hash=hashlib.sha256(x_api_key.encode()).hexdigest()[:16],
                role=role,
            )
    raise HTTPException(status_code=403, detail="Invalid API key")
