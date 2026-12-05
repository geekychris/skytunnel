"""SSH host keys must be verified: an unknown host key is refused."""

from __future__ import annotations

import asyncssh
import pytest

from tunnelctl.agent.tunnel import SingleTunnel
from tunnelctl.config import EndpointConfig, GlobalConfig, TunnelConfig


class _OpenServer(asyncssh.SSHServer):
    def begin_auth(self, username):
        return False  # no authentication required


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
