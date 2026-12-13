import asyncio
import hmac
import json
import os
import shutil
import signal
import struct
import tempfile
import threading
from contextlib import aclosing, asynccontextmanager
from pathlib import Path
from typing import Literal

import cli_session
import psutil
from audio_files import AudioSettings, Compression, ExportError, Format, convert_file
from exports import export_audio
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from library import APPLE, CATALOG, ROOT, Transfer, directory, replace_model, size
from mcp_host import MCPHost, MCPSettings
from pydantic import BaseModel, Field
from runtime import Runtime
from speech import Speech, begin_speech, item, load_model

TOKEN = os.environ.get("TTS_TOKEN")
CLI_TOKEN = cli_session.TOKEN
ROOT.mkdir(exist_ok=True, parents=True)
runtime = Runtime("mps" if APPLE else "cpu")
jobs = {}
agent = MCPHost(ROOT)


async def monitor_parent():
    # A development reload or abrupt termination can bypass Tauri's Exit event.
    original = os.getppid()
    while True:
        await asyncio.sleep(1)
        if os.getppid() != original or os.getppid() == 1:
            if os.getpgrp() == os.getpid():
                os.killpg(os.getpgrp(), signal.SIGTERM)
            else:
                os.kill(os.getpid(), signal.SIGTERM)
            return


@asynccontextmanager
async def lifespan(app):
    watcher = (
        asyncio.create_task(monitor_parent())
        if os.name == "posix" and os.environ.get("TTS_MANAGED")
        else None
    )
    if not APPLE:
        try:
            import torch

            if torch.cuda.is_available():
                runtime.device = runtime.default_device = "cuda"
        except ImportError:
            pass
    await agent.restore(runtime, inventory)
    app.state.cli_error = None
    if os.getenv("TTS_MANAGED") and os.getenv("TTS_CLI_PORT"):
        try:
            cli_session.install(ROOT, int(os.environ["TTS_CLI_PORT"]))
        except OSError:
            app.state.cli_error = "CLI unavailable. Check write access to ~/.tts-studio/bin and restart TTS Studio."
    try:
        yield
    finally:
        if watcher:
            watcher.cancel()
        if os.getenv("TTS_MANAGED"):
            cli_session.forget(ROOT)
        await agent.shutdown()
        await runtime.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def authorize(request: Request, call_next):
    cli = request.scope["path"].startswith("/cli/")
    if cli and (
        "origin" in request.headers
        or request.headers.get("host", "").split(":")[0] != "127.0.0.1"
    ):
        return JSONResponse({"detail": "Local CLI only"}, 403)
    expected = CLI_TOKEN if cli else TOKEN
    if not expected or not hmac.compare_digest(
        request.headers.get("authorization", "").encode(),
        ("Bearer " + expected).encode(),
    ):
        return JSONResponse({"detail": "Unauthorized"}, 401)
    return await call_next(request)


def inventory():
    result = {}
    for key, m in CATALOG.items():
        path = directory(m)
        used = size(path)
        state = (
            "installed"
            if (path / ".complete").is_file()
            else "paused"
            if used
            else "available"
        )
        result[key] = dict(
            bytes=used, **(jobs[key].info() if key in jobs else {"state": state})
        )
        if key in runtime.updates:
            result[key].update(
                runtime.updates[key].info(),
            )
            result[key]["state"] = "updating"
    return result


@app.get("/health")
async def health():
    if (
        runtime.process
        and runtime.process.returncode is not None
        and not runtime.lock.locked()
    ):
        async with runtime.lock:
            if runtime.process and runtime.process.returncode is not None:
                await runtime.close()
    rss = 0
    if runtime.process:
        try:
            rss = psutil.Process(runtime.process.pid).memory_info().rss
        except (OSError, psutil.Error):
            pass
    return {
        "status": "ready",
        "device": runtime.device,
        "model_id": runtime.active,
        "loading": runtime.loading,
        "models": inventory(),
        "free": shutil.disk_usage(ROOT).free,
        "rss": rss,
        "mcp": agent.status(),
        "audio": AudioSettings.read(ROOT).status(),
        "cli": str(ROOT / "bin" / cli_session.COMMAND),
        "cli_error": getattr(app.state, "cli_error", None),
    }


@app.post("/agents/enable")
async def enable_agents(settings: MCPSettings):
    await agent.enable(settings, runtime, inventory)


@app.post("/agents/disable")
async def disable_agents():
    await agent.disable()


class Action(BaseModel):
    model_id: str
    action: Literal["download", "pause", "cancel", "delete"]


@app.post("/models/manage")
async def manage(req: Action):
    key = req.model_id
    m = item(key)
    path = directory(m)
    if key in runtime.updates:
        raise HTTPException(409, "Update in progress")
    if key in (runtime.active, runtime.loading):
        raise HTTPException(409, "Unload this model first.")
    job = jobs.get(key)
    if job and job.state in ("downloading", "pausing", "cancelling"):
        if req.action in ("pause", "cancel"):
            job.state = "pausing" if req.action == "pause" else "cancelling"
            job.stop.set()
        else:
            raise HTTPException(409, "Transfer already in progress")
    elif req.action == "download":
        if (path / ".complete").exists():
            raise HTTPException(409, "Already installed")
        jobs[key] = Transfer(m)
        threading.Thread(target=jobs[key].run, daemon=True).start()
    elif req.action in ("cancel", "delete"):
        if req.action == "cancel" and (path / ".complete").exists():
            raise HTTPException(409, "Only partial transfers can be cancelled.")
        if path.exists():
            shutil.rmtree(path)
        jobs.pop(key, None)
    return await health()


class Load(BaseModel):
    model_id: str
    adapter: str
    local_path: str


@app.post("/models/load")
async def load(req: Load):
    m = item(req.model_id)
    if (
        m["adapter"] != req.adapter
        or Path(req.local_path).resolve() != directory(m).resolve()
    ):
        raise HTTPException(400, "Model and path must match the catalog")
    await load_model(runtime, req.model_id)
    return await health()


@app.post("/models/unload")
async def unload():
    async with runtime.lock:
        await runtime.close()
    return await health()


def wav(rate):
    return struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        0xFFFFFFFF,
        b"WAVE",
        b"fmt ",
        16,
        1,
        1,
        rate,
        rate * 2,
        2,
        16,
        b"data",
        0xFFFFFFFF,
    )


@app.post("/v1/audio/speech")
async def speech(req: Speech):
    stream = await begin_speech(runtime, req)
    try:
        first, rate = await anext(stream)
    except Exception as e:  # noqa: BLE001 - adapters can raise engine-specific exceptions
        raise HTTPException(500, f"Speech generation failed. {str(e)[:240]}")

    async def chunks():
        async with aclosing(stream):
            if req.response_format == "wav":
                yield wav(rate)
            yield first
            async for data, _ in stream:
                yield data

    return StreamingResponse(chunks(), media_type="audio/" + req.response_format)


@app.post("/audio/settings")
async def save_audio_settings(settings: AudioSettings):
    try:
        return await asyncio.to_thread(settings.save, ROOT)
    except (ExportError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/cli/status")
async def cli_status():
    state = await health()
    return {
        "active": state["model_id"],
        "device": state["device"],
        "loading": runtime.loading,
        "busy": runtime.lock.locked(),
        "models": [
            {
                "id": key,
                "name": m["name"],
                "voices": m["voices"],
                "languages": m["languages"],
                **state["models"][key],
            }
            for key, m in CATALOG.items()
        ],
    }


@app.post("/cli/manage")
async def cli_manage(req: Action):
    await manage(req)
    return inventory()[req.model_id]


class ModelId(BaseModel):
    model_id: str


@app.post("/cli/load")
async def cli_load(req: ModelId):
    await load_model(runtime, req.model_id)
    return {"active": runtime.active}


@app.post("/cli/unload")
async def cli_unload(req: ModelId):
    if runtime.lock.locked() or runtime.active != req.model_id:
        raise HTTPException(409, "Model is busy or not active")
    async with runtime.lock:
        await runtime.close()
    return {"unloaded": req.model_id}


@app.post("/cli/update")
async def cli_update(req: ModelId):
    key = req.model_id
    m = item(key)
    if key in runtime.updates or key in (runtime.active, runtime.loading):
        raise HTTPException(409, "Wait for updates and unload the model first")
    live = directory(m)
    if not (live / ".complete").is_file():
        raise HTTPException(409, "Install this model with pull first")
    with tempfile.TemporaryDirectory(dir=live.parent) as tmp:
        transfer = Transfer(m, Path(tmp) / "staged")
        runtime.updates[key] = transfer
        try:
            await asyncio.to_thread(replace_model, transfer, live)
            jobs.pop(key, None)
        except (RuntimeError, OSError) as exc:
            raise HTTPException(500, str(exc)) from exc
        finally:
            runtime.updates.pop(key, None)
    return {"updated": key, "revisions": json.loads((live / ".complete").read_text())}


class Render(BaseModel):
    model_id: str
    text: str = Field(min_length=1, max_length=50000)
    voice: str = "default"
    speed: float = Field(default=1, ge=0.75, le=2)
    format: Format | None = None
    compression: Compression | None = None
    bitrate: int | None = Field(default=None, ge=16, le=256)


@app.post("/cli/render")
async def render(req: Render):
    m = item(req.model_id)
    if not req.text.strip() or req.voice not in ("default", *m["voices"]):
        raise HTTPException(422, "Check input text and voice ID")
    speech_request = Speech(
        model=req.model_id, input=req.text, voice=req.voice, speed=req.speed
    )
    settings = AudioSettings.read(ROOT).override(req.format, req.compression)
    try:
        settings.codec(req.bitrate)
        if settings.requires_ffmpeg():
            settings.binary()
        await load_model(runtime, req.model_id)
        return await export_audio(
            runtime, speech_request, ROOT / "exports", "speech", settings, req.bitrate
        )
    except ExportError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (OSError, ValueError, RuntimeError, StopAsyncIteration) as exc:
        raise HTTPException(
            500, "Export failed. Check the voice, disk space and model in TTS Studio."
        ) from exc


class Convert(AudioSettings):
    source: Path


@app.post("/audio/convert")
async def convert(req: Convert):
    if not req.source.is_absolute():
        raise HTTPException(422, "Choose a local file.")
    try:
        return await asyncio.to_thread(convert_file, req, req.source, ROOT / "exports")
    except (ExportError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc
