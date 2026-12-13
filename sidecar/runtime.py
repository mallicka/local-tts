import asyncio
import gc
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import httpx
from library import ROOT, adapter_class

HERE = Path(__file__).resolve().parent


def provision(model):
    cls = adapter_class(model)
    if not cls.requirements:
        return sys.executable, None
    uv = ROOT / "bin" / ("uv.exe" if os.name == "nt" else "uv")
    env = ROOT / "engines" / cls.__name__.lower()
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    stamp = env / ".version"
    source = getattr(cls, "source", None)
    version = hashlib.sha256(
        str((cls.requirements, source, getattr(cls, "wheel", None))).encode()
    ).hexdigest()
    if not python.exists() or not stamp.exists() or stamp.read_text() != version:
        if not python.exists():
            subprocess.run([uv, "venv", "--python", sys.executable, env], check=True)
        backend_args = ["--torch-backend", "auto"] if sys.platform != "darwin" else []
        subprocess.run(
            [
                uv,
                "pip",
                "install",
                "--python",
                python,
                *backend_args,
                "numpy",
                "soundfile",
                "huggingface_hub",
                "httpx",
                *cls.requirements,
            ],
            check=True,
        )
        if getattr(cls, "wheel", None):
            subprocess.run(
                [uv, "pip", "install", "--python", python, "--no-deps", cls.wheel],
                check=True,
            )
        if source:
            with tempfile.TemporaryDirectory(dir=env) as tmp:
                archive = httpx.get(
                    "https://codeload.github.com/fishaudio/fish-speech/zip/" + source,
                    timeout=90,
                )
                archive.raise_for_status()
                from io import BytesIO

                with zipfile.ZipFile(BytesIO(archive.content)) as z:
                    z.extractall(tmp)
                shutil.copytree(
                    Path(tmp) / ("fish-speech-" + source),
                    env / "source",
                    dirs_exist_ok=True,
                )
        if model["adapter"] == "fish":
            (env / ".project-root").touch()
        stamp.write_text(version)
    return python, str(env / "source") if source else None


class Runtime:
    """The lock is held for a whole stream, including draining a cancelled request."""

    def __init__(self, device):
        self.lock = asyncio.Lock()
        self.updates = {}
        self.default_device = self.device = device
        self.process = self.active = self.loading = None

    async def frame(self):
        stream = self.process.stdout
        length, rate = struct.unpack("<II", await stream.readexactly(8))
        data = await stream.readexactly(length)
        if rate == 1:
            raise RuntimeError(data.decode(errors="replace"))
        return data, rate

    async def close(self):
        if self.process:
            p = self.process
            if p.returncode is None:
                p.stdin.close()
                try:
                    await asyncio.wait_for(p.wait(), 4)
                except TimeoutError:
                    p.kill()
                    await p.wait()
        self.active = self.process = None
        self.device = self.default_device
        gc.collect()

    async def load(self, model):
        async with self.lock:
            self.loading = model["id"]
            try:
                await self.close()
                exe, source = await asyncio.to_thread(provision, model)
                env = dict(
                    os.environ, PYTHONUNBUFFERED="1", PYTHONDONTWRITEBYTECODE="1"
                )
                env.pop("TTS_TOKEN", None)
                if source:
                    env["PYTHONPATH"] = source
                self.process = await asyncio.create_subprocess_exec(
                    str(exe),
                    str(HERE / "worker.py"),
                    model["id"],
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                    cwd=ROOT,
                    env=env,
                )
                device, _ = await asyncio.wait_for(self.frame(), 600)
                self.device = device.decode()
                self.active = model["id"]
            except BaseException:
                await self.close()
                raise
            finally:
                self.loading = None

    async def drain(self):
        try:
            self.process.stdin.write(b"stop\n")
            while (await asyncio.wait_for(self.frame(), 90))[0]:
                pass
        except Exception:
            await self.close()
        finally:
            self.lock.release()

    async def stream(self, request):
        complete = False
        try:
            self.process.stdin.write((json.dumps(request) + "\n").encode())
            while True:
                data, rate = await self.frame()
                if not data:
                    complete = True
                    break
                yield data, rate
        except RuntimeError:
            complete = True
            raise
        finally:
            if complete:
                self.lock.release()
            else:
                asyncio.create_task(self.drain())
