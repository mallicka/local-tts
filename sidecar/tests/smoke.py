"""Opt-in real model test. Use the installed runtime and an existing model directory."""

import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx


def smoke():
    token = secrets.token_hex()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with httpx.Client(
        base_url=f"http://127.0.0.1:{port}",
        headers={"Authorization": "Bearer " + token},
        timeout=120,
        trust_env=False,
    ) as client:
        child = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "server:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ, TTS_TOKEN=token),
        )
        try:
            for _ in range(200):
                try:
                    if client.get("/health").is_success:
                        break
                except httpx.ConnectError:
                    time.sleep(0.1)
            m = "kokoro"
            home = Path(os.environ.get("TTS_HOME", Path.home() / ".tts-studio"))
            path = next((home / "models").glob("*/Kokoro-82M*"))
            loaded = client.post(
                "/models/load",
                json={"model_id": m, "adapter": "kokoro", "local_path": str(path)},
            )
            assert loaded.is_success, loaded.text
            url = "/v1/audio/speech"
            for cancel in (True, False):
                body = {
                    "model": m,
                    "input": "Hello from the desktop reader. " * (10 if cancel else 2),
                    "speed": 1.15,
                }
                with client.stream("POST", url, json=body) as response:
                    if not response.is_success:
                        raise RuntimeError(response.read())
                    stream = response.iter_bytes()
                    assert next(stream).startswith(b"RIFF")
                    audio = next(stream)
                    if not cancel:
                        audio += b"".join(stream)
                    assert len(audio) > 5000
                    print(
                        "Cancelled" if cancel else "Completed", len(audio), "PCM bytes"
                    )
            assert client.post("/models/unload").json()["model_id"] is None
        finally:
            child.terminate()
            child.wait(timeout=15)


if __name__ == "__main__":
    smoke()
