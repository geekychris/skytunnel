"""Bearer-token authentication for the management API."""

from __future__ import annotations

import hmac
import os
import secrets
import sys

from fastapi import HTTPException, Request, status

TOKEN_ENV_VAR = "TUNNELCTL_API_TOKEN"


def resolve_api_token(configured: str = "") -> tuple[str, bool]:
    """Return (token, generated). Order: config, env var, random."""
    token = configured or os.environ.get(TOKEN_ENV_VAR, "")
    if token:
        return token, False
    return secrets.token_urlsafe(32), True


def announce_generated_token(token: str) -> None:
    """Print a generated token once to stderr (never to the logging system)."""
    print(
        f"tunnelctl: no API token configured; generated one for this run: {token}\n"
        f"tunnelctl: set {TOKEN_ENV_VAR} (or global.api_token) to make it stable.",
        file=sys.stderr,
    )


async def require_token(request: Request) -> None:
    """FastAPI dependency: reject requests without a valid bearer token."""
    expected: str = request.app.state.tunnelctl.api_token
    header = request.headers.get("authorization", "")
    scheme, _, supplied = header.partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(
        supplied.strip().encode(), expected.encode()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid API token",
            headers={"WWW-Authenticate": "Bearer"},
        )
