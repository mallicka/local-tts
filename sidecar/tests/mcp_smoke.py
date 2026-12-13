"""Opt-in Apple Silicon test with the installed Kokoro model and a temporary MCP listener."""

import asyncio
import hashlib
import os
import secrets
import socket
import sys
import tempfile
import wave
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
from mcp_host import MCPHost


async def smoke(root):
    # Exercise the private control path without reading or changing desktop MCP settings.
    server.agent = MCPHost(root)
    server.TOKEN = secrets.token_hex()
    agent_token = secrets.token_hex()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    async with (
        server.lifespan(server.app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=server.app),
            base_url="http://desktop",
            headers={"Authorization": f"Bearer {server.TOKEN}"},
        ) as desktop,
    ):
        (
            await desktop.post(
                "/agents/enable",
                json={
                    "port": port,
                    "digest": hashlib.sha256(agent_token.encode()).hexdigest(),
                },
            )
        ).raise_for_status()
        async with (
            httpx.AsyncClient(
                headers={"Authorization": f"Bearer {agent_token}"},
                timeout=600,
                trust_env=False,
            ) as http,
            streamable_http_client(
                f"http://127.0.0.1:{port}/mcp", http_client=http
            ) as (read, write, _),
            ClientSession(read, write) as agent,
        ):
            await agent.initialize()

            async def call(name, **args):
                result = await agent.call_tool(name, args)
                assert not result.isError, result.content
                return result.structuredContent

            inventory = await call("list_models")
            assert any(
                m["model_id"] == "kokoro" and m["state"] == "installed"
                for m in inventory["models"]
            )
            await call("load_model", model_id="kokoro")
            assert (await desktop.get("/health")).json()["model_id"] == "kokoro"
            audio = await call(
                "synthesize",
                model_id="kokoro",
                voice="af_heart",
                text="Hello from TTS Studio. This file was created by a local agent.",
            )
            with wave.open(audio["path"]) as wav:
                assert wav.getparams()[:3] == (1, 2, 24000)
                data = wav.readframes(wav.getnframes())
                assert (
                    len(data) == wav.getnframes() * 2 and len(data) > 5000 and any(data)
                )
            print(
                "Generated a valid, non-silent WAV",
                audio["duration_seconds"],
                "seconds",
            )
            await call("unload_model", model_id="kokoro")
        (await desktop.post("/agents/disable", json={})).raise_for_status()
        assert not server.agent.status()["running"]


if __name__ == "__main__":
    os.environ.pop("TTS_MANAGED", None)
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(smoke(Path(tmp)))
