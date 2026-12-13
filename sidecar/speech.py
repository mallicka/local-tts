"""One local inference contract for desktop playback and MCP file exports."""

from pathlib import Path
from typing import Literal

from fastapi import HTTPException
from library import CATALOG, directory
from pydantic import BaseModel, Field
from runtime import Runtime


def item(key):
    if key not in CATALOG:
        raise HTTPException(404, "Unknown model")
    return CATALOG[key]


class Speech(BaseModel):
    model: str
    input: str = Field(min_length=1, max_length=50000)
    voice: str = "default"
    speed: float = Field(default=1, ge=0.75, le=2)
    response_format: Literal["wav", "pcm"] = "wav"
    reference: str | None = None


async def load_model(runtime: Runtime, model_id: str):
    m = item(model_id)
    if model_id in runtime.updates:
        raise HTTPException(409, "Wait for the model update to finish")
    if runtime.lock.locked():
        raise HTTPException(409, "Wait for the current operation to finish")
    if not (directory(m) / ".complete").exists():
        raise HTTPException(409, "Download this model first")
    if (
        runtime.active == model_id
        and runtime.process
        and runtime.process.returncode is None
    ):
        return
    try:
        await runtime.load(m)
    except Exception as e:  # noqa: BLE001 - adapters can raise engine-specific exceptions
        raise HTTPException(500, f"Could not load {m['name']}. {str(e)[:350]}")


async def begin_speech(runtime: Runtime, req: Speech):
    """On success the caller must consume or close the stream to release its lock."""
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
    return runtime.stream(req.model_dump())
