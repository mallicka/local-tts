"""Agent access is limited to catalog IDs, built-in voices and new audio files."""

from pathlib import Path
from typing import Annotated

from audio_files import AudioSettings, Compression, ExportError, Format
from exports import NAME_PATTERN, AudioFile, export_audio
from fastapi import HTTPException
from library import CATALOG
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field
from speech import Speech
from speech import load_model as load_local
from typing_extensions import TypedDict


class ModelList(TypedDict):
    active_model: str | None
    loading: str | None
    busy: bool
    models: list[dict]


class Loaded(TypedDict):
    model_id: str
    voices: list[str]


def make_app(host, runtime, inventory):
    server = FastMCP(
        "TTS Studio",
        instructions="List models, load an installed model, then synthesize audio on this computer. The desktop and agents share one local model.",
        stateless_http=True,
        json_response=True,
        log_level="WARNING",
        max_request_body_size=512 * 1024,
        transport_security=TransportSecuritySettings(
            allowed_hosts=[f"127.0.0.1:{host.port}"],
            allowed_origins=[],
        ),
    )

    @server.tool()
    async def list_models() -> ModelList:
        """List model IDs, installation state, valid voices, languages and current engine activity."""
        states = inventory()
        return {
            "active_model": runtime.active,
            "loading": runtime.loading,
            "busy": runtime.lock.locked(),
            "models": [
                {
                    "model_id": key,
                    "name": entry["name"],
                    "state": states[key]["state"],
                    "voices": entry["voices"],
                    "languages": entry["languages"],
                }
                for key, entry in CATALOG.items()
            ],
        }

    @server.tool()
    async def load_model(model_id: str) -> Loaded:
        """Load an installed model by ID. Replaces the shared model. First use can install dependencies."""
        try:
            await load_local(runtime, model_id)
        except HTTPException as exc:
            if exc.status_code >= 500:
                raise ValueError(
                    "Model load failed. Check Model Hub in TTS Studio."
                ) from None
            raise ValueError(exc.detail) from None
        return {"model_id": model_id, "voices": CATALOG[model_id]["voices"]}

    @server.tool()
    async def unload_model(model_id: str) -> dict[str, str]:
        """Free the named active model when idle. Does not delete any files."""
        if runtime.lock.locked() or runtime.active != model_id:
            raise ValueError(
                "Check list_models for the active model and wait until idle."
            )
        async with runtime.lock:
            await runtime.close()
        return {"unloaded": model_id}

    @server.tool()
    async def synthesize(
        model_id: str,
        text: Annotated[str, Field(min_length=1, max_length=50000)],
        voice: str = "default",
        speed: Annotated[float, Field(ge=0.75, le=2)] = 1.0,
        name: Annotated[str, Field(pattern=NAME_PATTERN)] = "speech",
        format: Format | None = None,
        compression: Compression | None = None,
    ) -> AudioFile:
        """Save text as an audio file using app export defaults or explicit format and compression with the loaded model. Use a listed voice and an optional filename prefix (no extension). Returns the absolute path and audio metadata."""
        req = Speech(model=model_id, input=text, voice=voice, speed=speed)
        if runtime.lock.locked():
            raise ValueError("The engine is busy. Retry after the current operation.")
        host.exporting = True
        try:
            settings = AudioSettings.read(host.folder.parent).override(
                format, compression
            )
            result = await export_audio(runtime, req, host.folder, name, settings)
        except ExportError as exc:
            raise ValueError(str(exc)) from None
        except HTTPException as exc:
            raise ValueError(exc.detail) from None
        except OSError:
            raise ValueError(
                "Cannot save audio. Check disk space and folder permissions."
            ) from None
        except Exception:  # noqa: BLE001 - redact worker errors at the agent boundary
            raise ValueError(
                "Synthesis failed. Check the voice in Model Hub or try shorter text."
            ) from None
        finally:
            host.exporting = False
        host.last_file = Path(result["path"]).name
        return result

    return server.streamable_http_app()
