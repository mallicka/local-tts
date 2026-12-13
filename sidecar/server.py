import asyncio
import hmac
import os
import shutil
import signal
import struct
import threading
from contextlib import aclosing, asynccontextmanager
from pathlib import Path
from typing import Literal

import psutil
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from library import APPLE, CATALOG, ROOT, Transfer, directory, size
from pydantic import BaseModel, Field
from runtime import Runtime

TOKEN = os.environ.get("TTS_TOKEN")
ROOT.mkdir(exist_ok=True, parents=True)
runtime = Runtime("mps" if APPLE else "cpu")
jobs = {}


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
    yield
    if watcher:
        watcher.cancel()
    await runtime.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def authorize(request: Request, call_next):
    if not TOKEN or not hmac.compare_digest(
        request.headers.get("authorization", "").encode(), ("Bearer " + TOKEN).encode()
    ):
        return JSONResponse({"detail": "Unauthorized"}, 401)
    return await call_next(request)


def item(key):
    if key not in CATALOG:
        raise HTTPException(404, "Unknown model")
    return CATALOG[key]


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
    }


class Action(BaseModel):
    model_id: str
    action: Literal["download", "pause", "cancel", "delete"]


@app.post("/models/manage")
async def manage(req: Action):
    key = req.model_id
    m = item(key)
    path = directory(m)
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
    if runtime.lock.locked():
        raise HTTPException(409, "Wait for the current operation to finish")
    if not (directory(m) / ".complete").exists():
        raise HTTPException(409, "Download this model first")
    try:
        await runtime.load(m)
    except Exception as e:
        raise HTTPException(500, f"Could not load {m['name']}. {str(e)[:350]}")
    return await health()


@app.post("/models/unload")
async def unload():
    async with runtime.lock:
        await runtime.close()
    return await health()


class Speech(BaseModel):
    model: str
    input: str = Field(min_length=1, max_length=50000)
    voice: str = "default"
    speed: float = Field(default=1, ge=0.75, le=2)
    response_format: Literal["wav", "pcm"] = "wav"
    reference: str | None = None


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
    m = item(req.model)
    if not req.input.strip():
        raise HTTPException(422, "Empty text")
    if req.voice == "default":
        req.voice = m["voices"][0]
    if req.voice not in m["voices"]:
        raise HTTPException(422, "Unknown voice")
    if req.reference and (not m.get("clone") or not Path(req.reference).is_file()):
        raise HTTPException(422, "Check the reference audio file")
    await runtime.lock.acquire()
    if req.model != runtime.active:
        runtime.lock.release()
        raise HTTPException(409, "Load the selected model first")
    stream = runtime.stream(req.model_dump())
    try:
        first, rate = await anext(stream)
    except Exception as e:
        raise HTTPException(500, f"Speech generation failed. {str(e)[:240]}")

    async def chunks():
        async with aclosing(stream):
            if req.response_format == "wav":
                yield wav(rate)
            yield first
            async for data, _ in stream:
                yield data

    return StreamingResponse(chunks(), media_type="audio/" + req.response_format)
