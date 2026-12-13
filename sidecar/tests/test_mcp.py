"""Use the official client against a real listener with a deterministic local worker."""

import asyncio
import hashlib
import socket
import wave
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import httpx
import library
import pytest
import server
from audio_files import AudioSettings, find_ffmpeg
from fastapi import HTTPException
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp_host import MCPHost, MCPSettings
from runtime import Runtime

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def settings(token):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return MCPSettings(
            port=sock.getsockname()[1],
            digest=hashlib.sha256(token.encode()).hexdigest(),
        )


@pytest.fixture
async def studio(tmp_path, monkeypatch):
    engine = Runtime("cpu")
    host = MCPHost(tmp_path)
    monkeypatch.setattr(library, "MODELS", tmp_path / "models")
    monkeypatch.setattr(server, "TOKEN", "desktop-secret")
    monkeypatch.setattr(server, "agent", host)
    monkeypatch.setattr(server, "runtime", engine)
    path = library.directory(library.CATALOG["kokoro"])
    path.mkdir(parents=True)
    (path / ".complete").touch()

    async def load(model):
        engine.active = model["id"]
        engine.process = SimpleNamespace(returncode=None)

    async def close():
        engine.process = engine.active = None

    async def stream(req):
        try:
            assert req["voice"] == "af_heart" and not req["reference"]
            yield b"\x01\x00" * 120, 24000
            if req["input"] == "fail":
                raise RuntimeError("private worker info")
            yield b"\x02\x00" * 120, 24000
        finally:
            engine.lock.release()

    monkeypatch.setattr(engine, "load", load)
    monkeypatch.setattr(engine, "close", close)
    monkeypatch.setattr(engine, "stream", stream)
    try:
        yield host, engine
    finally:
        await host.shutdown()


@asynccontextmanager
async def connect(host, token="agent-secret"):
    async with (
        httpx.AsyncClient(
            trust_env=False, headers={"Authorization": f"Bearer {token}"}
        ) as client,
        streamable_http_client(
            f"http://127.0.0.1:{host.port}/mcp", http_client=client
        ) as (read, write, _),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        yield session


async def test_real_protocol_and_files(studio):
    host, engine = studio
    await host.enable(settings("agent-secret"), engine, server.inventory)
    async with connect(host) as session:
        tools = (await session.list_tools()).tools
        assert {t.name for t in tools} == {
            "list_models",
            "load_model",
            "unload_model",
            "synthesize",
        }
        result = (await session.call_tool("list_models")).structuredContent
        assert result["active_model"] is None
        entry = next(m for m in result["models"] if m["model_id"] == "kokoro")
        assert entry["state"] == "installed" and "af_heart" in entry["voices"]
        model = {"model_id": "kokoro"}
        assert not (await session.call_tool("load_model", model)).isError
        assert engine.active == "kokoro"
        paths = set()
        for _ in range(2):
            result = await session.call_tool(
                "synthesize", dict(model, text="Hello 🌎", name="test")
            )
            assert not result.isError, result.content
            audio = result.structuredContent
            path = Path(audio["path"])
            assert path.parent == host.folder and path.name == host.last_file
            assert audio["uri"] == path.as_uri() and audio["duration_seconds"] == 0.01
            assert audio["bytes"] == path.stat().st_size == 524
            with wave.open(str(path)) as wav:
                assert wav.getparams()[:4] == (1, 2, 24000, 240)
                assert len(wav.readframes(241)) == 480
            paths.add(path)
        assert len(paths) == 2
        assert not (await session.call_tool("unload_model", model)).isError
        assert engine.active is None


@pytest.mark.skipif(not find_ffmpeg(), reason="Requires FFmpeg")
async def test_mcp_export_defaults_and_override(studio):
    host, engine = studio
    AudioSettings(format="m4a", compression="none").save(host.folder.parent)
    await host.enable(settings("agent-secret"), engine, server.inventory)
    async with connect(host) as session:
        model = {"model_id": "kokoro"}
        assert not (await session.call_tool("load_model", model)).isError
        args = {**model, "text": "Hello"}
        for options, ext in [
            ({}, "m4a"),
            ({"format": "wav", "compression": "high"}, "wav"),
        ]:
            result = await session.call_tool("synthesize", args | options)
            assert not result.isError, result.content
            info = result.structuredContent
            assert info["format"] == ext and Path(info["path"]).suffix == "." + ext
            assert info["sample_rate"] == (12000 if ext == "wav" else 24000)


async def test_validation_cleanup_and_busy(studio):
    host, engine = studio
    await host.enable(settings("agent-secret"), engine, server.inventory)
    async with connect(host) as session:
        for missing in ("../../bad", "chatterbox"):
            assert (
                await session.call_tool("load_model", {"model_id": missing})
            ).isError
        args = {"model_id": "kokoro", "text": "hello"}
        assert (await session.call_tool("synthesize", args)).isError
        engine.active = "kokoro"
        async with engine.lock:
            for name in ("synthesize", "load_model", "unload_model"):
                params = args if name == "synthesize" else {"model_id": "kokoro"}
                assert (await session.call_tool(name, params)).isError
        for patch in (
            {"voice": "nope"},
            {"name": "../bad"},
            {"name": "/tmp/out"},
            {"speed": 8},
            {"text": " "},
            {"text": "fail"},
        ):
            result = await session.call_tool("synthesize", args | patch)
            assert result.isError and "private worker info" not in str(result)
            assert not engine.lock.locked()
            assert not list(host.folder.glob("*"))
        assert not (await session.call_tool("synthesize", args)).isError


async def test_auth_isolation_restore_and_revoke(studio):
    host, engine = studio
    config = settings("agent-secret")
    assert not host.status()["enabled"]
    auth = {"Authorization": "Bearer agent-secret"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=server.app), base_url="http://test"
    ) as private:
        assert (await private.get("/health", headers=auth)).status_code == 401
        assert (
            await private.post("/agents/enable", json=config.model_dump(), headers=auth)
        ).status_code == 401
        private.headers["Authorization"] = "Bearer desktop-secret"
        assert (
            await private.post("/agents/enable", json=config.model_dump())
        ).is_success
        assert "agent-secret" not in host.config.read_text()
        assert config.digest not in str(host.status())
        await host.shutdown()
        await host.restore(engine, server.inventory)
        assert host.status()["running"]
        url = f"http://127.0.0.1:{config.port}"
        async with httpx.AsyncClient(base_url=url, trust_env=False) as client:
            for token in ("", "Bearer desktop-secret", "Bearer wrong"):
                assert (
                    await client.post("/mcp", headers={"Authorization": token})
                ).status_code == 401
            assert (await client.get("/health", headers=auth)).status_code == 404
            assert (
                await client.post("/agents/disable", headers=auth)
            ).status_code == 404
            for key, value in (
                ("Host", "example.org"),
                ("Origin", "https://example.org"),
            ):
                res = await client.post("/mcp", json={}, headers=auth | {key: value})
                assert res.status_code in (403, 421)
        async with connect(host) as session:
            assert not (await session.call_tool("list_models")).isError
        assert (await private.post("/agents/disable", json={})).is_success
        assert not host.config.exists() and not host.status()["running"]
        with pytest.raises(OSError):
            await asyncio.open_connection("127.0.0.1", config.port)
        config.digest = hashlib.sha256(b"replacement").hexdigest()
        await host.enable(config, engine, server.inventory)
        async with httpx.AsyncClient(base_url=url, trust_env=False) as client:
            assert (await client.get("/mcp", headers=auth)).status_code == 401


async def test_port_collision_and_bad_config_are_recoverable(studio):
    host, engine = studio
    config = settings("unused")
    with socket.socket() as other:
        other.bind(("127.0.0.1", config.port))
        other.listen()
        with pytest.raises(HTTPException, match="Port unavailable"):
            await host.enable(config, engine, server.inventory)
        assert not host.status()["enabled"]
        host.config.write_text(config.model_dump_json())
        await host.restore(engine, server.inventory)
        assert host.status()["error"] and not host.status()["running"]
    host.config.write_text("broken")
    await host.restore(engine, server.inventory)
    assert host.status()["error"]
    await host.disable()
    await host.enable(config, engine, server.inventory)
    assert host.status()["running"] and not host.status()["error"]
