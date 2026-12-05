"""Bearer-token authentication for the management API."""

from __future__ import annotations

import hmac
import logging
import os
import secrets

from fastapi import HTTPException, Request

logger = logging.getLogger(__name__)

TOKEN_ENV_VAR = "TUNNELCTL_API_TOKEN"


def resolve_api_token(configured: str = "") -> str:
    """Return the API token: config, then env var, else a random one (logged once)."""
    token = configured or os.environ.get(TOKEN_ENV_VAR, "")
    if token:
        return token
    token = secrets.token_urlsafe(32)
    logger.warning(
        "No API token configured (global.api_token / %s); generated one for this run: %s",
        TOKEN_ENV_VAR,
        token,
    )
    return token


async def require_token(request: Request) -> None:
    """FastAPI dependency: reject requests without the correct bearer token."""
    expected: str = request.app.state.tunnelctl.api_token
    header = request.headers.get("authorization", "")
    scheme, _, supplied = header.partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(
        supplied.strip().encode(), expected.encode()
    ):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid API token",
            headers={"WWW-Authenticate": "Bearer"},
        )
