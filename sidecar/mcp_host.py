"""Optional loopback listener. Its bearer token cannot access the private desktop API."""

import asyncio
import hashlib
import hmac
import os
import socket
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from fastapi import HTTPException
from pydantic import BaseModel, Field
from starlette.datastructures import Headers
from starlette.responses import Response


class MCPSettings(BaseModel):
    port: int = Field(ge=1024, le=65535)
    digest: str = Field(pattern="^[a-f0-9]{64}$")


class EmbeddedServer(uvicorn.Server):
    # Only the outer sidecar owns process signals.
    def capture_signals(self):
        return nullcontext()


class MCPHost:
    def __init__(self, root: Path):
        self.config = root / "mcp.json"
        self.folder = root / "exports"
        self.port = 17843
        self.exporting = False
        self.error = self.last_file = None
        self._server = self._task = self._digest = None
        self._lock = asyncio.Lock()

    def status(self):
        running = self._digest is not None and not self._task.done()
        return {
            "enabled": running or self.config.is_file(),
            "exporting": self.exporting,
            "running": running,
            "port": self.port,
            "error": self.error,
            "folder": str(self.folder),
            "last_file": self.last_file,
        }

    def _protected(self, app):
        async def handle(scope, receive, send):
            if scope["type"] == "http":
                auth = Headers(scope=scope).getlist("authorization")
                valid = (
                    self._digest is not None
                    and len(auth) == 1
                    and auth[0].startswith("Bearer ")
                    and hmac.compare_digest(
                        hashlib.sha256(auth[0][7:].encode()).hexdigest(), self._digest
                    )
                )
                if not valid:
                    return await Response(
                        status_code=401, headers={"WWW-Authenticate": "Bearer"}
                    )(scope, receive, send)
            await app(scope, receive, send)

        return handle

    async def _serve(self, server, sock):
        with sock:
            try:
                await server.serve(sockets=[sock])
            except (SystemExit, Exception):  # noqa: BLE001 - isolate the embedded server
                # A failed optional listener must never terminate desktop speech.
                self.error = "MCP could not start. Turn it off and try again."

    async def _start(self, settings, runtime, inventory):
        from mcp_tools import make_app

        self.port = settings.port
        self.error = None
        app = make_app(self, runtime, inventory)
        self._server = EmbeddedServer(
            uvicorn.Config(
                self._protected(app),
                access_log=False,
                log_config=None,
                ws="none",
                proxy_headers=False,
                lifespan="on",
                limit_concurrency=32,
                timeout_graceful_shutdown=3,
            )
        )
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if os.name == "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", self.port))
            sock.listen()
        except OSError:
            sock.close()
            raise HTTPException(409, "Port unavailable. Choose another port.") from None
        self._task = asyncio.create_task(self._serve(self._server, sock))
        while not self._server.started:
            if self._task.done():
                raise HTTPException(503, "MCP listener could not start.")
            await asyncio.sleep(0.01)
        self._digest = settings.digest

    async def restore(self, runtime, inventory):
        if not self.config.is_file():
            return
        try:
            settings = MCPSettings.model_validate_json(self.config.read_bytes())
            await self._start(settings, runtime, inventory)
        except HTTPException as exc:
            self.error = exc.detail
        except Exception:  # noqa: BLE001 - keep playback available even if MCP setup fails
            self.error = "Check MCP settings. Turn the server off and back on."

    async def enable(self, settings, runtime, inventory):
        async with self._lock:
            if self.config.exists() or self._digest is not None:
                raise HTTPException(409, "Turn off MCP before changing its connection.")
            try:
                await self._start(settings, runtime, inventory)
                with TemporaryDirectory(dir=self.config.parent) as tmp:
                    file = Path(tmp) / "mcp.json"
                    file.write_text(settings.model_dump_json(), encoding="utf-8")
                    os.replace(file, self.config)
            except HTTPException:
                await self.shutdown()
                raise
            except Exception as exc:
                await self.shutdown()
                raise HTTPException(
                    503, "Could not start MCP. Check setup and writable storage."
                ) from exc
            except asyncio.CancelledError:
                await self.shutdown()
                raise

    async def disable(self):
        async with self._lock:
            await self.shutdown()
            try:
                self.config.unlink(missing_ok=True)
            except OSError as exc:
                self.error = "MCP stopped but could restart. Check permissions on mcp.json and turn it off again."
                raise HTTPException(500, self.error) from exc
            self.error = None

    async def shutdown(self):
        self._digest = None
        if self._task:
            self._server.should_exit = True
            await self._task
            self._task = self._server = None
