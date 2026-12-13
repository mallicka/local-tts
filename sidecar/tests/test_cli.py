"""Run the installed console client against the real local routes and a disposable library."""

import json
import os
import site
import socket
import subprocess
import sys
import threading
import time
import venv
import wave
from pathlib import Path
from types import SimpleNamespace

import cli_session
import httpx
import library
import pytest
import server
import uvicorn
from audio_files import find_ffmpeg
from mcp_host import MCPHost
from runtime import Runtime


@pytest.fixture
def studio(tmp_path, monkeypatch):
    engine = Runtime("cpu")
    state = SimpleNamespace(revision="initial", text=None)
    monkeypatch.setattr(library, "MODELS", tmp_path / "models")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    monkeypatch.setattr(server, "TOKEN", "desktop-test")
    monkeypatch.setattr(server, "CLI_TOKEN", cli_session.TOKEN)
    monkeypatch.setattr(server, "runtime", engine)
    monkeypatch.setattr(server, "jobs", {})
    monkeypatch.setattr(server, "agent", MCPHost(tmp_path))

    def download(transfer):
        transfer.path.mkdir(parents=True)
        (transfer.path / "weights").write_text(state.revision)
        if state.revision == "failure":
            transfer.state = "error"
            transfer.error = "Integrity check failed"
            return
        (transfer.path / ".complete").write_text(json.dumps({"repo": state.revision}))
        transfer.state = "installed"

    async def load(model):
        engine.active = model["id"]
        engine.process = SimpleNamespace(returncode=None, pid=os.getpid())

    async def close():
        engine.process = engine.active = None

    async def stream(req):
        try:
            state.text = req["input"]
            yield b"\x10\x00" * 2400, 24000
        finally:
            engine.lock.release()

    monkeypatch.setattr(library.Transfer, "run", download)
    monkeypatch.setattr(engine, "load", load)
    monkeypatch.setattr(engine, "close", close)
    monkeypatch.setattr(engine, "stream", stream)
    state.path = library.directory(library.CATALOG["kokoro"])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        state.url = f"http://127.0.0.1:{port}"
        cli_session.install(tmp_path, port)
        config = uvicorn.Config(
            server.app, lifespan="off", log_level="error", ws="none"
        )
        api = uvicorn.Server(config)
        thread = threading.Thread(
            target=api.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(200):
                if api.started:
                    break
                time.sleep(0.01)
            assert api.started
            yield state
        finally:
            api.should_exit = True
            thread.join(5)
            cli_session.forget(tmp_path)
            assert not (tmp_path / "cli-session.json").exists()


def cli(root, *args, stdin="", code=0):
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-X",
            "utf8",
            str(root / "bin" / "studio_cli.py"),
            *args,
            "--json",
        ],
        cwd=root,
        env={**os.environ, "TTS_HOME": str(root)},
        capture_output=True,
        check=False,
        encoding="utf-8",
        input=stdin,
        timeout=30,
    )
    assert result.returncode == code, result.stderr
    return json.loads(result.stderr if code else result.stdout)


def test_scoped_session(studio, tmp_path):
    session = tmp_path / "cli-session.json"
    if os.name == "posix":
        assert session.stat().st_mode & 0o077 == 0
        assert os.access(tmp_path / "bin" / cli_session.COMMAND, os.X_OK)
    with httpx.Client(
        base_url=studio.url,
        trust_env=False,
        headers={"Authorization": "Bearer " + cli_session.TOKEN},
    ) as client:
        assert client.get("/cli/status").status_code == 200
        assert client.get("/health").status_code == 401
        assert (
            client.get(
                "/cli/status", headers={"Authorization": "Bearer desktop-test"}
            ).status_code
            == 401
        )
        for headers in [{"Origin": "http://example.com"}, {"Host": "example.com"}]:
            assert client.get("/cli/status", headers=headers).status_code == 403
    cli_session.forget(tmp_path)
    assert "Open TTS Studio" in cli(tmp_path, "status", code=1)["error"]


def test_platform_launcher_in_home_with_spaces(studio, tmp_path):
    home = tmp_path / "Studio User"
    root = home / ".tts-studio"
    env = root / ".venv"
    venv.EnvBuilder(with_pip=False).create(env)
    # Reuse the CI runner's packages without fetching dependencies in the test.
    packages = next(env.rglob("site-packages"))
    (packages / "studio-tests.pth").write_text("\n".join(site.getsitepackages()))
    port = int(studio.url.rsplit(":", 1)[1])
    cli_session.install(root, port)
    launcher = root / "bin" / cli_session.COMMAND
    result = subprocess.run(
        [str(launcher), "status", "--json"],
        env={
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "TTS_HOME": str(root),
        },
        cwd=tmp_path,
        check=True,
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )
    assert json.loads(result.stdout)["active"] is None


def test_model_lifecycle(studio, tmp_path):
    def command(*args, **kwargs):
        return cli(tmp_path, *args, **kwargs)

    assert command("ls", "--installed") == []
    assert "Unknown model" in command("pull", "../invalid", code=1)["error"]
    assert command("create", "kokoro")["state"] == "installed"
    assert "af_heart" in command("show", "kokoro")["voices"]
    assert "partial" in command("cancel", "kokoro", code=1)["error"]
    assert command("load", "kokoro")["active"] == "kokoro"
    for action in ("rm", "update"):
        assert "unload" in command(action, "kokoro", code=1)["error"].lower()
    assert command("stop") == {"unloaded": "kokoro"}
    studio.revision = "failure"
    assert "Integrity" in command("update", "kokoro", code=1)["error"]
    assert (studio.path / "weights").read_text() == "initial"
    studio.revision = "new"
    assert command("update", "kokoro")["revisions"] == {"repo": "new"}
    assert (studio.path / "weights").read_text() == "new"
    assert command("rm", "kokoro")["state"] == "available"
    assert not studio.path.exists()


def test_speech_and_overrides(studio, tmp_path):
    cli(tmp_path, "pull", "kokoro")
    target = tmp_path / "file with spaces.wav"
    text = "Hello, دنیا — $HOME"
    meta = cli(
        tmp_path, "run", "kokoro", "--voice", "af_heart", text, "-o", str(target)
    )
    assert studio.text == text and meta["path"] == str(target)
    assert meta["model_id"] == "kokoro" and meta["voice"] == "af_heart"
    assert not list((tmp_path / "exports").iterdir())
    with wave.open(str(target)) as audio:
        assert audio.getframerate() == 24000 and audio.getnframes() == 2400
    assert "exists" in cli(tmp_path, "say", "Hello", "-o", str(target), code=1)["error"]
    cli(tmp_path, "say", "-", "-o", str(target), "--force", stdin="via stdin")
    assert studio.text == "via stdin"
    assert (
        "matching"
        in cli(tmp_path, "say", "text", "-f", "mp3", "-o", str(target), code=1)["error"]
    )
    assert "error" in cli(tmp_path, "say", "text", "--format", "bad", code=2)
    assert "error" in cli(tmp_path, "say", "text", "--voice", "invalid", code=1)
    assert "error" in cli(tmp_path, "say", stdin=" ", code=1)
    result = cli(tmp_path, "say", stdin="last one")
    assert Path(result["path"]).parent == tmp_path / "exports"
    assert result["format"] == "wav" and result["compression"] == "none"


@pytest.mark.skipif(not find_ffmpeg(), reason="Requires FFmpeg")
def test_desktop_and_cli_share_settings(studio, tmp_path):
    cli(tmp_path, "pull", "kokoro")
    with httpx.Client(
        base_url=studio.url,
        trust_env=False,
        headers={"Authorization": "Bearer desktop-test"},
    ) as desktop:
        options = {"format": "mp3", "compression": "medium", "ffmpeg": find_ffmpeg()}
        assert desktop.post("/audio/settings", json=options).is_success
        speech = cli(tmp_path, "say", "hello")
        assert speech["format"] == "mp3" and speech["compression"] == "medium"
        assert Path(speech["path"]).stat().st_size > 0
        converted = desktop.post(
            "/audio/convert",
            json={**options, "format": "wav", "source": speech["path"]},
        )
        assert converted.is_success
        with wave.open(converted.json()["path"]) as wav:
            assert wav.getframerate() == 16000
        cli(tmp_path, "config", "-f", "wav", "-c", "none", "--ffmpeg", "auto")
        health = desktop.get("/health").json()["audio"]
        assert (health["format"], health["compression"], health["ffmpeg"]) == (
            "wav",
            "none",
            "",
        )
        assert cli(tmp_path, "say", "hello", "-f", "webm")["format"] == "webm"
        assert cli(tmp_path, "config")["format"] == "wav"
