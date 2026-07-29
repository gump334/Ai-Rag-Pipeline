"""Role-based access control — least privilege (Zero Trust).

reader   -> /chat
engineer -> /chat, /ingest
admin    -> everything
"""
from fastapi import Depends, HTTPException

from security.auth import Principal, authenticate

ROLE_RANK = {"reader": 1, "engineer": 2, "admin": 3}


def require_role(minimum: str):
    async def dependency(principal: Principal = Depends(authenticate)) -> Principal:
        if ROLE_RANK.get(principal.role, 0) < ROLE_RANK[minimum]:
            raise HTTPException(
                status_code=403,
                detail=f"Role '{principal.role}' lacks permission (requires {minimum}+)",
            )
        return principal

    return dependency
