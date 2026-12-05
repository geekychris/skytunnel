"""Reproduces SKYTUNNEL-2: unverified SSH host keys, public API bind, unauthenticated API."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from tunnelctl.agent.tunnel import SingleTunnel
from tunnelctl.api.app import create_app
from tunnelctl.config import GlobalConfig


@pytest.mark.asyncio
async def test_ssh_connect_does_not_disable_host_key_checking(sample_config, state_store):
    tunnel = SingleTunnel(
        sample_config.tunnels[0], sample_config.endpoints[0], sample_config.global_, state_store
    )
    conn = MagicMock()
    conn.forward_remote_port = AsyncMock()
    with patch("tunnelctl.agent.tunnel.asyncssh.connect", AsyncMock(return_value=conn)) as connect:
        await tunnel._connect()
    assert connect.call_args.kwargs.get("known_hosts") is not None, (
        "known_hosts=None disables SSH host key verification"
    )


def test_api_default_bind_is_loopback():
    assert GlobalConfig().api_host == "127.0.0.1"


@pytest.mark.asyncio
async def test_api_rejects_unauthenticated_calls(sample_config, state_store, tmp_path):
    app = create_app(sample_config, tmp_path / "config.yaml", state_store)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.get("/api/tunnels")
    assert resp.status_code == 401
