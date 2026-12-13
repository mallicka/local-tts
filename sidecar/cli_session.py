"""Install the console entry point and publish a scoped, per-run connection."""

import json
import os
import secrets
import tempfile
from pathlib import Path

TOKEN = secrets.token_hex(32)
SOURCES = Path(__file__).resolve().parent
COMMAND = "tts.cmd" if os.name == "nt" else "tts"
WINDOWS = """@echo off
setlocal DisableDelayedExpansion
"%~dp0..\\.venv\\Scripts\\python.exe" -I -X utf8 "%~dp0studio_cli.py" %*
exit /b %errorlevel%
"""
MAC = """#!/bin/sh
exec "$HOME/.tts-studio/.venv/bin/python" -I -X utf8 "$HOME/.tts-studio/bin/studio_cli.py" "$@"
"""


def install(root, port):
    folder = root / "bin"
    folder.mkdir(mode=0o700, exist_ok=True)
    files = {
        name: (SOURCES / name).read_bytes()
        for name in ("studio_cli.py", "audio_files.py")
    }
    files[COMMAND] = (
        WINDOWS.replace("\n", "\r\n").encode() if os.name == "nt" else MAC.encode()
    )
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        for name, data in files.items():
            dest = folder / name
            draft = Path(tmp) / name
            draft.write_bytes(data)
            draft.chmod(0o700 if name == COMMAND else 0o600)
            os.replace(draft, dest)
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as f:
        f.write(json.dumps({"port": port, "pid": os.getpid(), "token": TOKEN}).encode())
    os.replace(f.name, root / "cli-session.json")


def forget(root):
    path = root / "cli-session.json"
    if path.exists() and TOKEN in path.read_text(encoding="utf-8"):
        path.unlink(missing_ok=True)
