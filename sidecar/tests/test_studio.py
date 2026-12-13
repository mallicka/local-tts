import asyncio
import hashlib
import json
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import library
import pytest
import runtime
import server
from adapters import REGISTRY
from fastapi.testclient import TestClient
from worker import phrases


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "MODELS", tmp_path)
    monkeypatch.setattr(server, "TOKEN", "secret")
    monkeypatch.setattr(server, "jobs", {})
    monkeypatch.setattr(server, "runtime", runtime.Runtime("cpu"))
    return TestClient(server.app, headers={"Authorization": "Bearer secret"})


def test_catalog():
    raw = json.loads(Path(library.__file__).with_name("catalog.json").read_text())
    assert len(raw) == len(library.CATALOG)
    for item in raw:
        for device in ["mlx", "torch"]:
            if device in item:
                cls = REGISTRY[item["adapter"]][item[device].get("engine", device)]
                assert not cls.__abstractmethods__
                assert item[device]["repo"].count("/") == 1 and item["voices"]


def test_bad_input(client):
    assert TestClient(server.app).get("/health").status_code == 401
    assert client.get("/health").json()["model_id"] is None
    assert (
        client.post(
            "/models/load",
            json={
                "model_id": "kokoro",
                "adapter": "kokoro",
                "local_path": "/tmp/other",
            },
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/models/manage", json={"model_id": "../other", "action": "delete"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/v1/audio/speech", json={"model": "kokoro", "input": "Hi", "speed": 5}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/v1/audio/speech", json={"model": "kokoro", "input": "Hi"}
        ).status_code
        == 409
    )


def test_wav_and_pcm(client, monkeypatch):
    server.runtime.active = "kokoro"

    async def stream(req):
        assert req["voice"] == "af_heart"
        try:
            yield b"ab", 24000
            yield b"cd", 24000
        finally:
            server.runtime.lock.release()

    monkeypatch.setattr(server.runtime, "stream", stream)
    for fmt in ("wav", "pcm"):
        response = client.post(
            "/v1/audio/speech",
            json={"model": "kokoro", "input": "Hello", "response_format": fmt},
        )
        assert response.status_code == 200
        if fmt == "wav":
            assert response.content[:4] == b"RIFF"
            assert struct.unpack("<I", response.content[24:28]) == (24000,)
            assert response.content[44:] == b"abcd"
        else:
            assert response.content == b"abcd"
    assert (
        client.post(
            "/models/manage", json={"model_id": "kokoro", "action": "delete"}
        ).status_code
        == 409
    )


def test_swap_and_load_failure(monkeypatch):
    events = []

    class Process:
        returncode = None

        def __init__(self, id):
            self.stdin = self
            self.id = id
            self.stdout = asyncio.StreamReader()
            self.stdout.feed_data(
                struct.pack("<II", 3, 1 if id == "fish-s1" else 0) + b"cpu"
            )

        def close(self):
            events.append(("close", self.id))

        async def wait(self):
            events.append(("wait", self.id))

    async def start(exe, script, id, **kwargs):
        events.append(("start", id))
        return Process(id)

    monkeypatch.setattr(runtime, "provision", lambda m: (sys.executable, None))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", start)

    async def exercise():
        r = runtime.Runtime("cpu")
        await r.load(library.CATALOG["kokoro"])
        with pytest.raises(RuntimeError):
            await r.load(library.CATALOG["fish-s1"])
        assert not r.active and not r.process

    asyncio.run(exercise())
    assert events == [
        ("start", "kokoro"),
        ("close", "kokoro"),
        ("wait", "kokoro"),
        ("start", "fish-s1"),
        ("close", "fish-s1"),
        ("wait", "fish-s1"),
    ]


def test_resume_and_hash(client, monkeypatch):
    data = b"some weights"
    file = SimpleNamespace(
        rfilename="weights.safetensors",
        size=len(data),
        lfs=SimpleNamespace(sha256=hashlib.sha256(data).hexdigest()),
    )
    meta = SimpleNamespace(siblings=[file], sha="abc")
    monkeypatch.setattr(library.HfApi, "model_info", lambda *a, **k: meta)
    job = library.Transfer(library.CATALOG["qwen06"])
    job.path.mkdir(parents=True)
    (job.path / "weights.safetensors.abc.part").write_bytes(data[:4])

    class Transport:
        status_code = 206

        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def stream(self, method, url, headers):
            assert headers == {"Range": "bytes=4-"}
            return self

        def raise_for_status(self):
            pass

        def iter_bytes(self, n):
            yield data[4:]

    monkeypatch.setattr(library.httpx, "Client", Transport)
    job.run()
    assert job.state == "installed" and job.done == job.total
    assert (job.path / file.rfilename).read_bytes() == data


def test_chunking():
    assert list(phrases("Hello. World!日本語。")) == ["Hello.", "World!", "日本語。"]
    assert max(map(len, phrases("x" * 1000))) <= 280
