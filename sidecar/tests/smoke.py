"""Opt-in real model test. Use the installed runtime and an existing model directory."""

import os
import secrets
import socket
import struct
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
            roman_urdu = "Main daftar se kaam karta hoon. Aap kya karte hain?"
            for text, cancel in (
                ("Hello from the desktop reader. " * 10, True),
                (roman_urdu, False),
                ("**" + roman_urdu + '"', False),
                ("The next request still works.", False),
            ):
                body = {
                    "model": m,
                    "input": text,
                    "speed": 1.0,
                }
                with client.stream("POST", url, json=body) as response:
                    if not response.is_success:
                        raise RuntimeError(response.read())
                    stream = response.iter_bytes()
                    # HTTP chunks need not align with the WAV header or PCM frames.
                    data = bytearray()
                    for chunk in stream:
                        data.extend(chunk)
                        if cancel and len(data) > 5044:
                            break
                    assert data[:4] == b"RIFF" and data[8:12] == b"WAVE"
                    assert struct.unpack_from("<I", data, 24)[0] == 24000
                    audio = data[44:]
                    assert len(audio) > 5000
                    if not cancel:
                        assert len(audio) % 2 == 0 and any(audio)
                        assert client.get("/health").json()["model_id"] == m
                    print(
                        "Cancelled" if cancel else "Completed", len(audio), "PCM bytes"
                    )
            assert client.post("/models/unload").json()["model_id"] is None
        finally:
            child.terminate()
            child.wait(timeout=15)


if __name__ == "__main__":
    smoke()
