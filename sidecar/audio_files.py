"""Audio export settings and local FFmpeg conversion shared by the CLI and engine."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ValidationError

Format = Literal["wav", "mp3", "webm", "m4a"]
Compression = Literal["none", "low", "medium", "high"]
LEVELS = ("none", "low", "medium", "high")
FORMATS = ("wav", "mp3", "webm", "m4a")
BITS = {"mp3": (192, 128, 80, 48), "webm": (128, 80, 48, 24), "m4a": (0, 96, 64, 32)}
WAV_RATES = (0, 22050, 16000, 12000)
CODECS = {"mp3": "MP3", "webm": "Opus VBR", "m4a": "AAC"}


class ExportError(ValueError):
    pass


def find_ffmpeg():
    candidates = [
        shutil.which("ffmpeg"),
        "/opt/homebrew/bin/ffmpeg",
        "/usr/local/bin/ffmpeg",
    ]
    return next(
        (p for p in candidates if p and Path(p).is_absolute() and Path(p).is_file()), ""
    )


def execute(binary, args):
    path = Path(binary)
    if (
        not path.is_absolute()
        or path.name.lower() != ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        or not path.is_file()
    ):
        raise ExportError(
            "Choose an absolute path to FFmpeg in Settings → Audio exports."
        )
    try:
        result = subprocess.run(
            [str(path), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=10 if args == ["-version"] else 600,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env={
                key: value
                for key, value in os.environ.items()
                if key not in ("TTS_TOKEN", "TTS_STUDIO_TOKEN", "HF_TOKEN", "FFREPORT")
            },
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ExportError(
            "FFmpeg failed. Check the executable, source audio, available codecs and free disk space."
        ) from exc
    return result.stdout.decode("utf-8", errors="replace")


class AudioSettings(BaseModel):
    format: Format = "wav"
    compression: Compression = "none"
    ffmpeg: str = ""

    @classmethod
    def read(cls, root):
        try:
            return cls.model_validate_json((root / "audio.json").read_bytes())
        except (OSError, ValidationError):
            return cls()

    def status(self):
        return {**self.model_dump(), "detected": find_ffmpeg(), "profiles": profiles()}

    def save(self, root):
        version = None
        if self.ffmpeg or self.requires_ffmpeg():
            version = self.verify()
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            path = Path(tmp) / "audio.json"
            path.write_text(self.model_dump_json(), encoding="utf-8")
            os.replace(path, root / "audio.json")
        return {**self.status(), "version": version}

    def verify(self):
        version = execute(self.binary(), ["-version"])
        if not version.startswith("ffmpeg version "):
            raise ExportError("That executable did not identify itself as FFmpeg.")
        return version.splitlines()[0][:128]

    def binary(self):
        binary = self.ffmpeg or find_ffmpeg()
        if not binary:
            raise ExportError(
                "FFmpeg is required. Install it or choose WAV with no compression."
            )
        return binary

    def requires_ffmpeg(self):
        return self.format != "wav" or self.compression != "none"

    def override(self, fmt=None, compression=None):
        return AudioSettings(
            format=fmt or self.format,
            compression=compression or self.compression,
            ffmpeg=self.ffmpeg,
        )

    def sample_rate(self, source_rate, bitrate=None):
        if self.format == "wav":
            return WAV_RATES[LEVELS.index(self.compression)] or source_rate
        if self.format == "m4a" and self.compression == "none" and not bitrate:
            return source_rate
        return 48000 if self.format == "webm" else 44100

    def codec(self, bitrate=None):
        index = LEVELS.index(self.compression)
        fmt = self.format
        if bitrate is not None and (fmt == "wav" or not 16 <= bitrate <= 256):
            raise ExportError("Use 16–256 kbps with MP3, WebM or M4A.")
        if fmt == "wav":
            return ["-c:a", "pcm_s16le"] + (
                ["-ac", "1", "-ar", str(WAV_RATES[index])] if index else []
            )
        if fmt == "m4a" and not index and not bitrate:
            return ["-c:a", "alac", "-movflags", "+faststart"]
        codec = {"mp3": "libmp3lame", "m4a": "aac", "webm": "libopus"}[fmt]
        rate = bitrate or BITS[fmt][index]
        args = [
            "-c:a",
            codec,
            "-b:a",
            f"{rate}k",
            "-ac",
            "1",
            "-ar",
            "48000" if fmt == "webm" else "44100",
        ]
        if fmt == "webm":
            args.extend(
                ["-vbr", "on", "-application", "audio", "-compression_level", "10"]
            )
        if fmt == "m4a":
            args.extend(["-movflags", "+faststart"])
        return args

    def convert(self, source, output, bitrate=None):
        if not source.is_file():
            raise ExportError("Choose an existing audio file.")
        # Paths are local absolute filenames. Never invoke a shell or accept raw flags.
        execute(
            self.binary(),
            [
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-n",
                "-xerror",
                "-protocol_whitelist",
                "file,pipe",
                "-format_whitelist",
                "wav,mp3,mov,matroska,webm,ogg,flac,aac,aiff",
                "-i",
                str(source.resolve()),
                "-map",
                "0:a:0",
                "-map_metadata",
                "-1",
                "-vn",
                "-sn",
                "-dn",
                *self.codec(bitrate),
                str(output.absolute()),
            ],
        )
        if not output.is_file() or output.stat().st_size == 0:
            raise ExportError("FFmpeg produced no audio.")


def profiles():
    return {
        fmt: {
            level: (
                ("Original PCM" if i == 0 else f"PCM · {WAV_RATES[i]:,} Hz")
                if fmt == "wav"
                else "ALAC · lossless"
                if fmt == "m4a" and i == 0
                else f"{CODECS[fmt]} · {BITS[fmt][i]} kbps"
            )
            for i, level in enumerate(LEVELS)
        }
        for fmt in FORMATS
    }


def convert_file(settings, source, folder, output=None, force=False, bitrate=None):
    if output is None:
        folder.mkdir(exist_ok=True, mode=0o700)
        if folder.resolve() != folder.parent.resolve() / folder.name:
            raise ExportError("Choose a local exports directory.")
        output = folder / f"converted-{uuid4().hex}.{settings.format}"
    if output.exists() and output.samefile(source):
        raise ExportError("Choose a different destination from the input file.")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        draft = Path(tmp) / ("output." + settings.format)
        settings.convert(source, draft, bitrate)
        if force:
            os.replace(draft, output)
        else:
            os.link(draft, output)
    return {
        "path": str(output),
        "bytes": output.stat().st_size,
        "format": settings.format,
        "compression": settings.compression,
    }
