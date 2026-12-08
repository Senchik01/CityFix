"""In-memory admin session validation for the local educational demo."""
from fastapi import Header, HTTPException

admin_tokens: set[str] = set()


def require_admin(authorization: str | None = Header(default=None)):
    token = (authorization or "").removeprefix("Bearer ").strip()
    if token not in admin_tokens:
        raise HTTPException(401, "Admin login required")
    return token