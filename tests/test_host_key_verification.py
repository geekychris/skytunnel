"""SSH host keys must be verified: an unknown host key is refused."""

from __future__ import annotations

import asyncssh
import pytest

from tunnelctl.agent.tunnel import SingleTunnel
from tunnelctl.config import EndpointConfig, GlobalConfig, TunnelConfig
from tunnelctl.hostkeys import known_hosts_option


class _OpenServer(asyncssh.SSHServer):
    def begin_auth(self, username):
        return False  # no authentication required


def test_insecure_flag_disables_verification():
    assert known_hosts_option("/nonexistent", insecure=True) is None


@pytest.mark.parametrize("val", ["1", "true", "YES"])
def test_insecure_env_var_disables_verification(monkeypatch, val):
    monkeypatch.setenv("TUNNELCTL_INSECURE_SKIP_HOST_KEY_CHECK", val)
    assert known_hosts_option("/nonexistent") is None


def test_secure_by_default_even_with_env_unset(monkeypatch, tmp_path):
    monkeypatch.delenv("TUNNELCTL_INSECURE_SKIP_HOST_KEY_CHECK", raising=False)
    assert known_hosts_option(str(tmp_path / "missing")) is not None


def test_tilde_expansion(monkeypatch, tmp_path):
    monkeypatch.delenv("TUNNELCTL_INSECURE_SKIP_HOST_KEY_CHECK", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "kh").write_text("")
    assert known_hosts_option("~/kh") == str(tmp_path / "kh")


async def _connect_with_known_hosts(tmp_path, state_store, trusted_key, server_key):
    client_key = asyncssh.generate_private_key("ssh-ed25519")
    key_file = tmp_path / "client_key"
    client_key.write_private_key(str(key_file))
    server = await asyncssh.listen(
        "127.0.0.1", 0, server_host_keys=[server_key], server_factory=_OpenServer
    )
    port = server.sockets[0].getsockname()[1]
    kh = tmp_path / "known_hosts"
    kh.write_text(f"[127.0.0.1]:{port} {trusted_key.export_public_key().decode()}")
    tunnel = SingleTunnel(
        TunnelConfig(name="web", internal_host="127.0.0.1", internal_port=80,
                     remote_port=8080, endpoints=["ep"]),
        EndpointConfig(name="ep", host="127.0.0.1", port=port, user="u", key_file=str(key_file)),
        GlobalConfig(known_hosts=str(kh)),
        state_store,
    )
    try:
        await tunnel._connect()
    finally:
        if tunnel._conn is not None:
            tunnel._conn.close()
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_changed_host_key_is_refused(tmp_path, monkeypatch, state_store):
    monkeypatch.setenv("HOME", str(tmp_path))
    trusted = asyncssh.generate_private_key("ssh-ed25519")
    actual = asyncssh.generate_private_key("ssh-ed25519")
    with pytest.raises(asyncssh.HostKeyNotVerifiable):
        await _connect_with_known_hosts(tmp_path, state_store, trusted, actual)


@pytest.mark.asyncio
async def test_known_host_key_is_accepted(tmp_path, monkeypatch, state_store):
    monkeypatch.setenv("HOME", str(tmp_path))
    key = asyncssh.generate_private_key("ssh-ed25519")
    # Host key check passes; any later failure must not be a host-key error.
    try:
        await _connect_with_known_hosts(tmp_path, state_store, key, key)
    except asyncssh.HostKeyNotVerifiable:
        pytest.fail("known key was refused")
    except Exception:
        pass


@pytest.mark.asyncio
async def test_unknown_host_key_is_refused(tmp_path, monkeypatch, state_store):
    # Empty HOME: no ~/.ssh/known_hosts, so the server's key is unknown.
    monkeypatch.setenv("HOME", str(tmp_path))

    client_key = asyncssh.generate_private_key("ssh-ed25519")
    key_file = tmp_path / "client_key"
    client_key.write_private_key(str(key_file))

    server = await asyncssh.listen(
        "127.0.0.1",
        0,
        server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")],
        # auth is irrelevant: host-key verification happens before it
        server_factory=_OpenServer,
    )
    port = server.sockets[0].getsockname()[1]

    tunnel = SingleTunnel(
        TunnelConfig(
            name="web",
            internal_host="127.0.0.1",
            internal_port=80,
            remote_port=8080,
            endpoints=["ep"],
        ),
        EndpointConfig(name="ep", host="127.0.0.1", port=port, user="u", key_file=str(key_file)),
        GlobalConfig(),
        state_store,
    )
    try:
        with pytest.raises(asyncssh.HostKeyNotVerifiable):
            await tunnel._connect()
    finally:
        if tunnel._conn is not None:
            tunnel._conn.close()
        server.close()
        await server.wait_closed()
