"""Catalog, disk accounting and resumable, revision-pinned HF transfers."""

import fnmatch
import hashlib
import json
import os
import platform
import shutil
import threading
from pathlib import Path

import httpx
from huggingface_hub import HfApi, get_token, hf_hub_url

ROOT = Path(os.getenv("TTS_HOME", Path.home() / ".tts-studio"))
MODELS = ROOT / "models"
APPLE = platform.system() == "Darwin" and platform.machine() == "arm64"
CATALOG = {
    m["id"]: m for m in json.loads(Path(__file__).with_name("catalog.json").read_text())
}


def backend(m):
    return "mlx" if APPLE and "mlx" in m else "torch"


def variant(m):
    return m[backend(m)]


def directory(m):
    path = MODELS / variant(m)["repo"]
    if not path.resolve().is_relative_to(MODELS.resolve()):
        raise ValueError("Unsafe model path")
    return path


def size(path):
    try:
        return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    except FileNotFoundError:
        return 0


class Transfer:
    def __init__(self, model, staging=None):
        self.m = model
        self.current = directory(model) if staging else None
        self.path = staging or directory(model)
        self.stop = threading.Event()
        self.state = "downloading"
        self.error = ""
        self.total = self.done = 0

    def info(self):
        return {
            "state": self.state,
            "error": self.error,
            "total": self.total,
            "done": self.done,
        }

    def run(self):
        try:
            spec = variant(self.m)
            token = get_token()
            files = []
            revisions = {}
            for source in [spec, *spec.get("extras", [])]:
                repo = source["repo"]
                meta = HfApi().model_info(
                    repo, files_metadata=True, token=token, timeout=30
                )
                revisions[repo] = meta.sha
                files.extend(
                    (repo, meta.sha, f)
                    for f in meta.siblings
                    if any(
                        fnmatch.fnmatch(f.rfilename, p)
                        for p in source.get("files", ["*"])
                    )
                    and not f.rfilename.startswith(".")
                    and not f.rfilename.endswith((".md", ".mp4"))
                )
            if not files or any(f.size is None for _, _, f in files):
                raise RuntimeError("No complete file manifest available")
            self.total = sum(f.size for _, _, f in files)
            self.path.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(self.path).free + size(self.path) < self.total:
                raise RuntimeError("Not enough free space for this model")
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            with httpx.Client(
                follow_redirects=True, timeout=60, headers=headers
            ) as client:
                for repo, revision, f in files:
                    if self.stop.is_set():
                        return
                    dest = self.path / f.rfilename
                    if not dest.resolve().is_relative_to(self.path.resolve()):
                        raise ValueError("Invalid model file")
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if self.current and f.lfs:
                        old = self.current / f.rfilename
                        if (
                            old.is_file()
                            and old.stat().st_size == f.size
                            and digest(old) == f.lfs.sha256
                        ):
                            shutil.copyfile(old, dest)
                            self.done += f.size
                            continue
                    part = dest.with_name(dest.name + "." + revision + ".part")
                    if (
                        dest.exists()
                        and dest.stat().st_size == f.size
                        and (not f.lfs or digest(dest) == f.lfs.sha256)
                    ):
                        self.done += f.size
                        continue
                    offset = part.stat().st_size if part.exists() else 0
                    if offset >= f.size:
                        offset = 0
                    url = hf_hub_url(repo, f.rfilename, revision=revision)
                    with client.stream(
                        "GET",
                        url,
                        headers={"Range": f"bytes={offset}-"} if offset else {},
                    ) as r:
                        r.raise_for_status()
                        if r.status_code != 206:
                            offset = 0
                        self.done += offset
                        with part.open("ab" if offset else "wb") as out:
                            for data in r.iter_bytes(256 * 1024):
                                if self.stop.is_set():
                                    return
                                out.write(data)
                                self.done += len(data)
                    if part.stat().st_size != f.size or (
                        f.lfs and digest(part) != f.lfs.sha256
                    ):
                        part.unlink()
                        raise RuntimeError(
                            "File integrity check failed. Retry download."
                        )
                    part.replace(dest)
            if self.stop.is_set():
                return
            (self.path / ".complete").write_text(json.dumps(revisions))
            self.state = "installed"
        except Exception as exc:
            self.state = "error"
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in (401, 403):
                self.error = "Accept the repository license on Hugging Face and set HF_TOKEN before launch."
            elif isinstance(exc, (RuntimeError, OSError)):
                self.error = str(exc)[:180]
            else:
                self.error = f"Download failed ({status or type(exc).__name__}). Check your connection and retry."
        finally:
            if self.stop.is_set():
                if self.state == "cancelling":
                    shutil.rmtree(self.path, ignore_errors=True)
                    self.state = "available"
                else:
                    self.state = "paused"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def adapter_class(m):
    from adapters import REGISTRY

    return REGISTRY[m["adapter"]][variant(m).get("engine", backend(m))]


def replace_model(transfer, live):
    """Stage and verify the entire new revision before switching directories."""
    transfer.run()
    if transfer.state != "installed":
        raise RuntimeError(transfer.error or "Model update interrupted")
    backup = live.with_name(live.name + ".previous")
    if backup.exists():
        raise RuntimeError("A previous update backup needs attention")
    live.rename(backup)
    try:
        transfer.path.rename(live)
    except OSError:
        backup.rename(live)
        raise
    shutil.rmtree(backup, ignore_errors=True)
