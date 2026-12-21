"""Shared FastAPI dependencies and security checks."""

from __future__ import annotations

from fastapi import Header, HTTPException, status

from app.core.config import settings
from app.core.security import verify_token


def require_local_auth(
    x_gstrecon_token: str | None = Header(default=None, alias="X-GSTRecon-Token"),
) -> None:
    """Enforce per-launch session token when GSTRECON_AUTH_TOKEN is configured."""
    if not verify_token(x_gstrecon_token, settings.auth_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing local session token.",
        )
