"""Bearer-token authentication for the management API."""

from __future__ import annotations

import hmac
import logging
import os
import secrets
import sys

from fastapi import HTTPException, Request

logger = logging.getLogger(__name__)

TOKEN_ENV_VAR = "TUNNELCTL_API_TOKEN"


def resolve_api_token(configured: str = "") -> str:
    """Return the API token: config, then env var, else a random one (logged once)."""
    token = configured or os.environ.get(TOKEN_ENV_VAR, "")
    if token:
        return token
    token = secrets.token_urlsafe(32)
    # Never put the credential in the log stream; show it once on the console.
    logger.warning(
        "No API token configured (set global.api_token or %s); generated a "
        "temporary one for this run (printed to stderr). It changes on every restart.",
        TOKEN_ENV_VAR,
    )
    print(f"tunnelctl: temporary API token: {token}", file=sys.stderr, flush=True)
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
