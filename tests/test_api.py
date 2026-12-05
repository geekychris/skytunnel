"""Tests for the FastAPI API routes."""

from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from tunnelctl.api.app import create_app

TOKEN = "test-token"


@pytest_asyncio.fixture
async def client(sample_config, state_store, tmp_path):
    config_path = tmp_path / "config.yaml"
    # Write a minimal config for reload tests
    import yaml

    data = {
        "global": sample_config.global_.model_dump(),
        "telegram": sample_config.telegram.model_dump(),
        "endpoints": [ep.model_dump() for ep in sample_config.endpoints],
        "tunnels": [t.model_dump() for t in sample_config.tunnels],
    }
    config_path.write_text(yaml.dump(data))

    sample_config.global_.api_token = TOKEN
    app = create_app(sample_config, config_path, state_store)
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"Authorization": f"Bearer {TOKEN}"},
    ) as c:
        yield c


@pytest.mark.asyncio
async def test_list_tunnels(client):
    resp = await client.get("/api/tunnels")
    assert resp.status_code == 200
    tunnels = resp.json()
    assert len(tunnels) == 2
    assert tunnels[0]["name"] == "web"


@pytest.mark.asyncio
async def test_list_endpoints(client):
    resp = await client.get("/api/endpoints")
    assert resp.status_code == 200
    endpoints = resp.json()
    assert len(endpoints) == 2


@pytest.mark.asyncio
async def test_get_status_empty(client):
    resp = await client.get("/api/status")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_add_and_remove_tunnel(client):
    # Add a tunnel
    resp = await client.post("/api/tunnels", json={
        "name": "new-tunnel",
        "internal_host": "192.168.1.50",
        "internal_port": 443,
        "remote_port": 9443,
        "protocol": "tcp",
    })
    assert resp.status_code == 200
    assert "added" in resp.json()["message"].lower()

    # Verify it's in the list
    resp = await client.get("/api/tunnels")
    names = [t["name"] for t in resp.json()]
    assert "new-tunnel" in names

    # Remove it
    resp = await client.delete("/api/tunnels/new-tunnel")
    assert resp.status_code == 200

    # Verify it's gone
    resp = await client.get("/api/tunnels")
    names = [t["name"] for t in resp.json()]
    assert "new-tunnel" not in names


@pytest.mark.asyncio
async def test_add_duplicate_tunnel(client):
    resp = await client.post("/api/tunnels", json={
        "name": "web",  # already exists
        "internal_host": "192.168.1.50",
        "internal_port": 80,
        "remote_port": 9080,
    })
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_remove_nonexistent_tunnel(client):
    resp = await client.delete("/api/tunnels/nonexistent")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_logs_empty(client):
    resp = await client.get("/api/logs")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_config_reload(client):
    resp = await client.post("/api/config/reload")
    assert resp.status_code == 200
    assert "reloaded" in resp.json()["message"].lower()


BAD_AUTH = [None, "Bearer wrong", "Basic test-token", ""]
PROTECTED = [("get", "/api/tunnels"), ("get", "/api/status"), ("post", "/api/config/reload")]


@pytest.mark.asyncio
@pytest.mark.parametrize("auth", BAD_AUTH)
@pytest.mark.parametrize("method,path", PROTECTED)
async def test_api_rejects_unauthenticated(client, auth, method, path):
    client.headers.pop("Authorization", None)
    headers = {"Authorization": auth} if auth is not None else {}
    resp = await client.request(method, path, headers=headers)
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_healthz_is_unauthenticated_and_minimal(client):
    client.headers.pop("Authorization", None)
    resp = await client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


@pytest.mark.asyncio
async def test_generated_token_not_logged(
    sample_config, state_store, tmp_path, monkeypatch, caplog, capsys
):
    monkeypatch.delenv("TUNNELCTL_API_TOKEN", raising=False)
    sample_config.global_.api_token = ""
    app = create_app(sample_config, tmp_path / "c.yaml", state_store)
    token = app.state.tunnelctl.api_token
    assert token not in caplog.text
    assert token in capsys.readouterr().err


@pytest.mark.asyncio
async def test_api_generates_token_when_unconfigured(
    sample_config, state_store, tmp_path, monkeypatch
):
    monkeypatch.delenv("TUNNELCTL_API_TOKEN", raising=False)
    app = create_app(sample_config, tmp_path / "c.yaml", state_store)
    generated = app.state.tunnelctl.api_token
    assert len(generated) >= 32
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        assert (await c.get("/api/tunnels")).status_code == 401
        ok = await c.get("/api/tunnels", headers={"Authorization": f"Bearer {generated}"})
        assert ok.status_code == 200
