"""Codec checks use real media and skip only when FFmpeg tools aren't installed."""

import json
import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path

import pytest
from audio_files import (
    FORMATS,
    LEVELS,
    AudioSettings,
    ExportError,
    convert_file,
    find_ffmpeg,
)

ffmpeg = find_ffmpeg()
probe = shutil.which("ffprobe")
media = pytest.mark.skipif(not (ffmpeg and probe), reason="Requires FFmpeg and FFprobe")


@pytest.fixture
def sample(tmp_path):
    path = tmp_path / "source audio.wav"
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        out.writeframes(
            b"".join(
                struct.pack("<h", int(12000 * math.sin(i / 10))) for i in range(48000)
            )
        )
    return path


def inspect(path):
    raw = subprocess.check_output(
        [
            probe,
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ]
    )
    data = json.loads(raw)
    assert len(data["streams"]) == 1
    assert float(data["format"]["duration"]) == pytest.approx(2.0, abs=0.1)
    return data["streams"][0]


@media
@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("level", LEVELS)
def test_audio_profile(fmt, level, sample, tmp_path):
    settings = AudioSettings(format=fmt, compression=level)
    result = convert_file(settings, sample, tmp_path / "exports")
    path = Path(result["path"])
    assert path.suffix == "." + fmt and result["bytes"] == path.stat().st_size
    stream = inspect(path)
    assert (
        stream["codec_name"]
        == {
            "wav": "pcm_s16le",
            "mp3": "mp3",
            "webm": "opus",
            "m4a": "alac" if level == "none" else "aac",
        }[fmt]
    )
    assert int(stream["sample_rate"]) == settings.sample_rate(24000)
    if fmt == "wav":
        assert (
            int(stream["sample_rate"])
            == (24000, 22050, 16000, 12000)[LEVELS.index(level)]
        )
    if fmt == "mp3":
        assert (
            int(stream["bit_rate"])
            == (192000, 128000, 80000, 48000)[LEVELS.index(level)]
        )


@media
def test_force_bitrate_and_failed_conversion(tmp_path, sample):
    target = tmp_path / "my audio.mp3"
    target.write_bytes(b"original")
    settings = AudioSettings(format="mp3")
    with pytest.raises(FileExistsError):
        convert_file(settings, sample, tmp_path, target)
    assert target.read_bytes() == b"original"
    with pytest.raises(ExportError):
        convert_file(settings, sample, tmp_path, sample, force=True)
    convert_file(settings, sample, tmp_path, target, force=True, bitrate=96)
    assert int(inspect(target)["bit_rate"]) == 96000
    before = target.read_bytes()
    sample.write_bytes(b"corrupted")
    with pytest.raises(ExportError):
        convert_file(settings, sample, tmp_path, target, force=True)
    assert before == target.read_bytes()
    assert set(tmp_path.iterdir()) == {target, sample}


def test_settings_without_ffmpeg(tmp_path, monkeypatch):
    monkeypatch.setattr("audio_files.find_ffmpeg", lambda: "")
    AudioSettings().save(tmp_path)
    with pytest.raises(ExportError, match="required"):
        AudioSettings(format="webm").save(tmp_path)
    with pytest.raises(ExportError, match="absolute"):
        AudioSettings(ffmpeg="a command").save(tmp_path)
    assert AudioSettings.read(tmp_path) == AudioSettings()
    for fmt, rate in [("wav", 80), ("mp3", 0), ("m4a", 257)]:
        with pytest.raises(ExportError, match="kbps"):
            AudioSettings(format=fmt).codec(rate)


@media
def test_custom_binary_and_saved_defaults(tmp_path):
    settings = AudioSettings(format="m4a", compression="medium", ffmpeg=ffmpeg)
    assert settings.save(tmp_path)["version"].startswith("ffmpeg version ")
    assert AudioSettings.read(tmp_path) == settings
    assert settings.override("webm").compression == "medium"
