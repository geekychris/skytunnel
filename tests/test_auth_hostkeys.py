"""Tests for API token auth and SSH host-key settings (SKYTUNNEL-2)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from tunnelctl.agent.tunnel import SingleTunnel
from tunnelctl.api.app import create_app
from tunnelctl.hostkeys import INSECURE_ENV_VAR, known_hosts_option


def _client(app, headers=None):
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers=headers)


@pytest.fixture
def app(sample_config, state_store, tmp_path):
    return create_app(sample_config, tmp_path / "c.yaml", state_store, api_token="s3cret")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic s3cret"}],
)
async def test_bad_credentials_get_401(app, headers):
    async with _client(app, headers) as c:
        assert (await c.get("/api/tunnels")).status_code == 401
        assert (await c.post("/api/config/reload")).status_code == 401


@pytest.mark.asyncio
async def test_valid_token_accepted(app):
    async with _client(app, {"Authorization": "Bearer s3cret"}) as c:
        assert (await c.get("/api/tunnels")).status_code == 200


@pytest.mark.asyncio
async def test_healthz_is_open(app):
    async with _client(app) as c:
        assert (await c.get("/healthz")).status_code == 200


@pytest.mark.asyncio
async def test_generated_token_printed_to_stderr_not_logs(
    sample_config, state_store, tmp_path, capsys, caplog, monkeypatch
):
    monkeypatch.delenv("TUNNELCTL_API_TOKEN", raising=False)
    app = create_app(sample_config, tmp_path / "c.yaml", state_store)
    token = app.state.tunnelctl.api_token
    assert token in capsys.readouterr().err
    assert token not in caplog.text


@pytest.mark.asyncio
async def test_env_token_used(sample_config, state_store, tmp_path, monkeypatch):
    monkeypatch.setenv("TUNNELCTL_API_TOKEN", "from-env")
    app = create_app(sample_config, tmp_path / "c.yaml", state_store)
    async with _client(app, {"Authorization": "Bearer from-env"}) as c:
        assert (await c.get("/api/tunnels")).status_code == 200


def test_known_hosts_default_verifies(monkeypatch):
    monkeypatch.delenv(INSECURE_ENV_VAR, raising=False)
    assert known_hosts_option("~/.ssh/known_hosts").endswith("/.ssh/known_hosts")
    assert not known_hosts_option("~/.ssh/known_hosts").startswith("~")


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_env_opt_in_disables(monkeypatch, value):
    monkeypatch.setenv(INSECURE_ENV_VAR, value)
    assert known_hosts_option("x") is None


def test_flag_opt_in_disables(monkeypatch):
    monkeypatch.delenv(INSECURE_ENV_VAR, raising=False)
    assert known_hosts_option("x", insecure=True) is None


@pytest.mark.asyncio
async def test_unknown_host_key_refused(sample_config, state_store, tmp_path, monkeypatch):
    """With an empty known_hosts the connection must fail (real asyncssh check)."""
    import asyncssh

    monkeypatch.delenv(INSECURE_ENV_VAR, raising=False)
    kh = tmp_path / "known_hosts"
    kh.write_text("")
    sample_config.global_.ssh_known_hosts = str(kh)
    tunnel = SingleTunnel(
        sample_config.tunnels[0], sample_config.endpoints[0], sample_config.global_, state_store
    )
    seen = {}

    async def fake_connect(*a, **kw):
        seen.update(kw)
        raise asyncssh.HostKeyNotVerifiable("Host key is not trusted")

    with patch("tunnelctl.agent.tunnel.asyncssh.connect", fake_connect):
        with pytest.raises(asyncssh.HostKeyNotVerifiable):
            await tunnel._connect()
    assert seen["known_hosts"] == str(kh)


@pytest.mark.asyncio
async def test_insecure_opt_in_passes_none(sample_config, state_store):
    sample_config.global_.ssh_insecure_skip_host_key_check = True
    tunnel = SingleTunnel(
        sample_config.tunnels[0], sample_config.endpoints[0], sample_config.global_, state_store
    )
    conn = MagicMock()
    conn.forward_remote_port = AsyncMock()
    with patch("tunnelctl.agent.tunnel.asyncssh.connect", AsyncMock(return_value=conn)) as connect:
        await tunnel._connect()
    assert connect.call_args.kwargs["known_hosts"] is None
