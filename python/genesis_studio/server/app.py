"""HTTP + WebSocket server: serves the web client and connects it to the command bus and runtime.

Wire protocol (see web/src/net.ts):

* client -> server: JSON ``{"op": ..., "rid": n, ...}``; every op gets a ``{"type": "reply", "rid": n, ...}``.
* server -> client JSON: ``stage``, ``status``, ``geometry`` (followed by one binary blob), ``log``, ``error``.
* server -> client binary: geometry blobs (tag 1) and pose frames (tag 2); see ``gsapi/geometry.py``.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import struct
from collections import deque
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web

from genesis_studio import __version__
from genesis_studio.core import codegen, project, registry
from genesis_studio.core.commands import Command, CommandBus, CommandError, command_from_json
from genesis_studio.core.stage import Stage, default_stage, set_project_dir
from genesis_studio.gsapi.geometry import POSE_FRAME
from genesis_studio.gsapi.runtime import Runtime
from genesis_studio.sdk.extension import Distribution, Extension, ExtensionContext, check_extension

WEB_DIST = Path(__file__).resolve().parent.parent / "web_dist"
SESSION = web.AppKey("session", object)
STARTUP_TASK = web.AppKey("startup_task", asyncio.Task)
POSE_TAG = struct.pack("<I", POSE_FRAME)
ASSET_EXTS = (".urdf", ".xml", ".obj", ".stl", ".glb", ".gltf", ".ply", ".usd", ".usda", ".usdc", ".usdz")


def _finite(obj: Any) -> Any:
    """Replace inf/nan (valid for Python's json, rejected by browsers' JSON.parse) with "inf"/"-inf"/"nan"."""
    if isinstance(obj, float) and not math.isfinite(obj):
        return "nan" if math.isnan(obj) else ("inf" if obj > 0 else "-inf")
    if isinstance(obj, dict):
        return {k: _finite(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_finite(v) for v in obj]
    return obj


def dumps(obj: Any) -> str:
    """The one JSON encoder for the wire: strict JSON that browsers can parse."""
    try:
        return json.dumps(obj, allow_nan=False)
    except ValueError:
        return json.dumps(_finite(obj), allow_nan=False)


def genesis_assets_dir() -> Path:
    import genesis

    return Path(genesis.__file__).resolve().parent / "assets"


class StudioSession:
    def __init__(
        self,
        project_path: str | Path | None,
        backend: str = "cpu",
        runtime: Runtime | None = None,
        stage: Stage | None = None,
        extensions: list[Extension] | None = None,
        distribution: Distribution | None = None,
    ):
        self.project_path = Path(project_path) if project_path else None
        set_project_dir(self.project_path)
        if stage is None and self.project_path is not None and project.stage_path(self.project_path).exists():
            stage = project.load(self.project_path)
        stage = stage or default_stage()
        self.bus = CommandBus(stage)
        self.saved_revision = 0  # a fresh or just-loaded stage is clean until the first edit
        # A runtime passed in (tests, attach mode) is shared: the session uses it but does not close it.
        self._owns_runtime = runtime is None
        self.runtime = runtime or Runtime(backend)
        self._previous_on_event = self.runtime.on_event
        self.runtime.on_event = self._from_runtime
        self.clients: set[ClientConn] = set()
        self.logs: deque[str] = deque(maxlen=300)
        self.loop: asyncio.AbstractEventLoop | None = None
        self.lock = asyncio.Lock()
        self.ready = False
        self.startup_error: str | None = None
        self.distribution = distribution
        self.extensions: dict[str, ExtensionContext] = {}
        for ext in extensions or []:
            self._activate(ext)

    def _activate(self, ext: Extension) -> None:
        try:
            check_extension(ext)
            if ext.id in self.extensions:
                raise ValueError(f"duplicate extension id {ext.id!r}")
            ctx = ExtensionContext(ext, self)
            ext.activate(ctx)
            self.extensions[ext.id] = ctx
            self.logs.append(f"# extension {ext.id} {ext.version} loaded")
        except Exception as e:  # noqa: BLE001 - one broken extension must not take the studio down
            self.logs.append(f"# ERROR: extension {getattr(ext, 'id', ext)!r} failed to load: {e}")

    # ------------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()
        try:
            await self.loop.run_in_executor(None, self.runtime.start)
            await asyncio.wrap_future(self.runtime.sync(self.bus.stage))
            self.ready = True
            self.log(f"# Genesis Studio {__version__} ready ({self.runtime.backend} backend)")
        except Exception as e:  # noqa: BLE001
            self.startup_error = str(e)
            self.error(f"Startup failed: {e}")

    async def close(self) -> None:
        for ctx in self.extensions.values():
            try:
                ctx.extension.deactivate()
            finally:
                ctx.dispose()
        if self._owns_runtime:
            await asyncio.get_running_loop().run_in_executor(None, self.runtime.close)
        else:
            self.runtime.on_event = self._previous_on_event  # a shared runtime outlives this session

    # ------------------------------------------------------------------ outbound
    def _from_runtime(self, kind: str, payload: Any) -> None:
        """Called on the runtime thread; hop onto the event loop."""
        if self.loop is not None and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self._dispatch_runtime_event, kind, payload)

    def _dispatch_runtime_event(self, kind: str, payload: Any) -> None:
        if kind == "poses":
            self._broadcast_bytes(payload)
        elif kind == "geometry":
            header, _blob = payload  # clients fetch the blob from header["url"] (gzip over HTTP)
            self._broadcast_json(header)
        elif kind == "status":
            self._broadcast_json({"type": "status", **payload})
            self._notify("status", payload)
        elif kind == "log":
            self.log(payload)
        elif kind == "error":
            self.error(payload)

    def _broadcast_json(self, msg: dict[str, Any]) -> None:
        data = dumps(msg)
        for client in list(self.clients):
            client.send(data)

    def _broadcast_bytes(self, data: bytes) -> None:
        for client in list(self.clients):
            client.send(data, droppable=data[:4] == POSE_TAG)

    def log(self, line: str) -> None:
        self.logs.append(line)
        self._broadcast_json({"type": "log", "line": line})

    def error(self, message: str) -> None:
        self.logs.append(f"# ERROR: {message}")
        self._broadcast_json({"type": "error", "message": message})

    def stage_message(self) -> dict[str, Any]:
        return {
            "type": "stage",
            "stage": self.bus.stage.to_json(),
            "history": self.bus.history(),
            "dirty": self.bus.revision != self.saved_revision,
            "project": str(self.project_path) if self.project_path else None,
        }

    def broadcast_stage(self) -> None:
        self._broadcast_json(self.stage_message())
        self._notify("stage", None)

    def _notify(self, event: str, payload: Any) -> None:
        for ctx in self.extensions.values():
            for handler in ctx.listeners.get(event, []):
                try:
                    handler(self.bus.stage.clone() if event == "stage" else payload)
                except Exception as e:  # noqa: BLE001
                    self.error(f"extension {ctx.id}: {event} handler failed: {e}")

    def branding(self) -> dict[str, Any]:
        d = self.distribution
        if d is None:
            return {"name": "Genesis Studio", "accent": None, "logo": None, "tagline": ""}
        return {"name": d.name, "accent": d.accent, "logo": "/branding/logo" if d.logo else None, "tagline": d.tagline}

    def hello(self, client: ClientConn) -> None:
        client.send(dumps({"type": "hello", "version": __version__, "logs": list(self.logs),
                                "startupError": self.startup_error, "branding": self.branding(),
                                "extensions": [ctx.manifest() for ctx in self.extensions.values()]}))
        client.send(dumps(self.stage_message()))
        client.send(dumps({"type": "status", **self.runtime.status()}))
        geom = self.runtime.geometry_message
        if geom is not None:
            client.send(dumps(geom[0]))

    # ------------------------------------------------------------------ inbound ops
    async def handle(self, msg: dict[str, Any]) -> Any:
        op = msg.get("op")
        if op == "command":
            return await self.execute(command_from_json(msg["name"], msg.get("args", {})))
        if isinstance(op, str) and "/" in op:
            ext_id, name = op.split("/", 1)
            ctx = self.extensions.get(ext_id)
            if ctx is None:
                raise KeyError(f"No extension {ext_id!r}")
            return await ctx.call_op(name, msg.get("args", {}))
        if op in ("undo", "redo"):
            return await self._undo_redo(op)
        if op == "control":
            return await asyncio.wrap_future(self.runtime.control(msg["action"], int(msg.get("steps", 1))))
        if op == "entity_state":
            node = self._node(msg["id"])
            return await asyncio.wrap_future(self.runtime.entity_state(node.id))
        if op == "preview_transform":
            name = self.bus.stage.entity(msg["id"]).name
            await asyncio.wrap_future(self.runtime.preview_transform(name, msg["pos"], msg["quat"]))
            return None
        if op == "describe":
            return registry.describe(msg["type"])
        if op == "list_types":
            return registry.keys(msg.get("root"))
        if op == "assets":
            return self._assets()
        if op == "save":
            return self._save(msg.get("path"))
        if op == "export_python":
            title = self.project_path.stem if self.project_path else "untitled"
            return {"code": codegen.export_script(self.bus.stage, title=title, backend=self.runtime.backend),
                    "filename": f"{title}.py"}
        raise ValueError(f"Unknown op {op!r}")

    async def execute(self, command: Command) -> dict[str, Any]:
        """Run a command through the bus and sync the scene; on a runtime failure the command is rolled back."""
        async with self.lock:
            entry = self.bus.execute(command)
            try:
                result = await asyncio.wrap_future(self.runtime.sync(self.bus.stage))
            except Exception as e:
                self.bus.discard_last()
                self.broadcast_stage()
                raise CommandError(str(e)) from e
            self.log(entry.python)
            self.broadcast_stage()
            return {"label": entry.command.label, **result}

    async def _undo_redo(self, which: str) -> dict[str, Any] | None:
        async with self.lock:
            entry = self.bus.undo() if which == "undo" else self.bus.redo()
            if entry is None:
                return None
            try:
                await asyncio.wrap_future(self.runtime.sync(self.bus.stage))
            except Exception as e:
                # Put the document back the way the runtime has it.
                self.bus.redo() if which == "undo" else self.bus.undo()
                self.broadcast_stage()
                raise CommandError(str(e)) from e
            self.log(f"# {which}: {entry.command.label}")
            self.broadcast_stage()
            return {"label": entry.command.label}

    def _save(self, path: str | None) -> dict[str, Any]:
        if path:
            self.project_path = Path(path).expanduser()
        if self.project_path is None:
            self.project_path = Path.cwd() / "untitled.gstudio"
        set_project_dir(self.project_path)
        written = project.save(self.bus.stage, self.project_path)
        self.saved_revision = self.bus.revision
        self.log(f"# saved {written}")
        self.broadcast_stage()
        return {"path": str(written)}

    def _node(self, ref: str):
        """Find a stage node by id or name."""
        for e in self.bus.stage.entities:
            if ref in (e.id, e.name):
                return e
        raise KeyError(f"No entity {ref!r}")

    def _assets(self) -> dict[str, Any]:
        """Genesis's bundled assets, plus files under the project's ``assets/`` folder (listed as ``assets/...``)."""
        files = []
        root = genesis_assets_dir()
        for dirpath, _dirs, names in os.walk(root):
            files += [str(Path(dirpath, n).relative_to(root)) for n in names if n.lower().endswith(ASSET_EXTS)]
        project_files = []
        if self.project_path is not None and (self.project_path / "assets").is_dir():
            for dirpath, _dirs, names in os.walk(self.project_path / "assets"):
                project_files += [str(Path(dirpath, n).relative_to(self.project_path))
                                  for n in names if n.lower().endswith(ASSET_EXTS)]
        return {"root": str(root), "files": sorted(files), "projectFiles": sorted(project_files)}


class ClientConn:
    """One connected browser. All outgoing messages go through one queue so they arrive in order.

    Pose frames are droppable: if the client falls behind, stale frames are skipped instead of queuing up.
    """

    MAX_PENDING_FRAMES = 4

    def __init__(self, ws: web.WebSocketResponse):
        self.ws = ws
        self.queue: asyncio.Queue = asyncio.Queue()
        self.pending_frames = 0
        self.task = asyncio.create_task(self._writer())

    def send(self, data: str | bytes, droppable: bool = False) -> None:
        if droppable:
            if self.pending_frames >= self.MAX_PENDING_FRAMES:
                return
            self.pending_frames += 1
        self.queue.put_nowait((data, droppable))

    async def _writer(self) -> None:
        while True:
            data, droppable = await self.queue.get()
            if droppable:
                self.pending_frames -= 1
            try:
                if isinstance(data, bytes):
                    await self.ws.send_bytes(data)
                else:
                    await self.ws.send_str(data)
            except (ConnectionResetError, RuntimeError):
                return

    async def close(self) -> None:
        self.task.cancel()


async def ws_handler(request: web.Request) -> web.WebSocketResponse:
    session: StudioSession = request.app[SESSION]
    # No permessage-deflate: pose frames are float32 binary that barely compresses, so it only costs CPU per frame.
    ws = web.WebSocketResponse(max_msg_size=0, heartbeat=20, compress=False)
    await ws.prepare(request)
    client = ClientConn(ws)
    session.hello(client)
    session.clients.add(client)
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            data = json.loads(msg.data)
            rid = data.get("rid")
            try:
                result = await session.handle(data)
                reply = {"type": "reply", "rid": rid, "ok": True, "result": result}
            except Exception as e:  # noqa: BLE001 - every failure goes back to the caller
                text = str(e).strip().splitlines()
                message = text[-1] if text else type(e).__name__
                reply = {"type": "reply", "rid": rid, "ok": False, "error": message}
                if data.get("op") in ("command", "undo", "redo", "control"):
                    session.error(message)
            client.send(dumps(reply))
    finally:
        session.clients.discard(client)
        await client.close()
    return ws


async def index(_request: web.Request) -> web.StreamResponse:
    page = WEB_DIST / "index.html"
    if page.exists():
        return web.FileResponse(page, headers={"Cache-Control": "no-cache"})
    return web.Response(
        text="<h1>Genesis Studio</h1><p>The web client is not built. Run <code>npm run build</code> in <code>web/</code>.</p>",
        content_type="text/html",
    )


async def extension_file(request: web.Request) -> web.StreamResponse:
    """Serve files that live next to an extension's panel scripts (no directory traversal)."""
    session: StudioSession = request.app[SESSION]
    ctx = session.extensions.get(request.match_info["ext"])
    filename = request.match_info["file"]
    if ctx is None or "/" in filename or "\\" in filename or filename.startswith("."):
        raise web.HTTPNotFound()
    for folder in ctx.asset_dirs():
        path = (folder / filename).resolve()
        if path.parent == folder and path.is_file():
            ctype = "text/javascript" if path.suffix in (".js", ".mjs") else None
            return web.FileResponse(path, headers={"Cache-Control": "no-cache",
                                                   **({"Content-Type": ctype} if ctype else {})})
    raise web.HTTPNotFound()


async def geometry_blob(request: web.Request) -> web.StreamResponse:
    """The mesh blob for one scene generation. Immutable, so browsers can cache it; gzip roughly halves it again."""
    session: StudioSession = request.app[SESSION]
    geom = session.runtime.geometry_message
    if geom is None or str(geom[0]["generation"]) != request.match_info["gen"]:
        raise web.HTTPNotFound()
    resp = web.Response(body=geom[1], content_type="application/octet-stream",
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})
    resp.enable_compression()
    return resp


async def branding_logo(request: web.Request) -> web.StreamResponse:
    d = request.app[SESSION].distribution
    if d is None or d.logo is None or not Path(d.logo).is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(d.logo)


def make_app(session: StudioSession) -> web.Application:
    app = web.Application()
    app[SESSION] = session
    app.router.add_get("/", index)
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/ext/{ext}/{file}", extension_file)
    app.router.add_get("/branding/logo", branding_logo)
    app.router.add_get("/geometry/{gen}.bin", geometry_blob)
    if (WEB_DIST / "assets").exists():
        app.router.add_static("/assets", WEB_DIST / "assets")

    async def on_startup(app):
        app[STARTUP_TASK] = asyncio.create_task(session.start())

    async def on_cleanup(app):
        await session.close()

    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app
