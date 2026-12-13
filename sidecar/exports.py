"""Shared, bounded file export for MCP and local CLI sessions."""

import asyncio
import os
import re
import tempfile
import wave
from contextlib import aclosing
from pathlib import Path
from uuid import uuid4

from audio_files import AudioSettings, ExportError
from speech import Speech, begin_speech
from typing_extensions import TypedDict

NAME_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


class AudioFile(TypedDict):
    path: str
    uri: str
    model_id: str
    voice: str
    sample_rate: int
    duration_seconds: float
    bytes: int
    format: str
    compression: str


async def export_audio(
    runtime,
    request: Speech,
    folder: Path,
    name: str,
    settings: AudioSettings,
    bitrate=None,
):
    if runtime.lock.locked():
        raise ExportError("The engine is busy. Retry after the current operation.")
    settings.codec(bitrate)
    if settings.requires_ffmpeg():
        settings.binary()
    # Make a complete seekable WAV before publishing a path. Bound memory to
    # one chunk and keep incomplete files out of the visible WAV collection.
    if not re.fullmatch(NAME_PATTERN, name):
        raise ValueError("Invalid filename prefix")
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.resolve() != folder.parent.resolve() / folder.name:
        raise OSError("Redirected exports folder")
    dest = folder / f"{name}-{uuid4().hex}.{settings.format}"
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        draft = Path(tmp) / "audio.part"
        with draft.open("xb") as file:
            stream = await begin_speech(runtime, request)
            async with aclosing(stream):
                first, rate = await anext(stream)
                with wave.open(file, "wb") as out:
                    out.setparams((1, 2, rate, 0, "NONE", "not compressed"))

                    def write(pcm, sample_rate):
                        if sample_rate != rate or len(pcm) % 2:
                            raise ValueError("Inconsistent audio")
                        if out.tell() + len(pcm) // 2 > rate * 3600:
                            raise ValueError("Audio exceeds one hour")
                        out.writeframesraw(pcm)

                    write(first, rate)
                    async for pcm, sample_rate in stream:
                        write(pcm, sample_rate)
                    frames = out.tell()
                    if not frames:
                        raise ValueError("No audio produced")
        if settings.requires_ffmpeg():
            converted = Path(tmp) / ("output." + settings.format)
            await asyncio.to_thread(settings.convert, draft, converted, bitrate)
            draft = converted
        os.replace(draft, dest)
    return {
        "path": str(dest),
        "uri": dest.as_uri(),
        "model_id": request.model,
        "voice": request.voice,
        "sample_rate": settings.sample_rate(rate, bitrate),
        "format": settings.format,
        "compression": settings.compression,
        "duration_seconds": round(frames / rate, 4),
        "bytes": dest.stat().st_size,
    }
