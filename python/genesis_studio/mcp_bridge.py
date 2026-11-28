"""MCP server for Genesis Studio: lets an agent (Claude Code, etc.) drive a running studio.

    gs-studio mcp --url ws://127.0.0.1:8765/ws

Runs over stdio and talks to the studio through the same WebSocket protocol as the browser, so every agent edit goes
through the command bus: it is undoable, shows up in the studio console as Genesis Python, and is visible live to
anyone watching the editor.

Register with Claude Code:

    claude mcp add genesis-studio -- gs-studio mcp
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from pathlib import PurePosixPath
from typing import Any

import aiohttp

DEFAULT_URL = "ws://127.0.0.1:8765/ws"
MORPH_FOR_EXT = {
    ".urdf": "morphs.URDF", ".xml": "morphs.MJCF",
    ".obj": "morphs.Mesh", ".stl": "morphs.Mesh", ".glb": "morphs.Mesh", ".gltf": "morphs.Mesh", ".ply": "morphs.Mesh",
    ".usd": "morphs.USD", ".usda": "morphs.USD", ".usdc": "morphs.USD", ".usdz": "morphs.USD",
}


class StudioError(Exception):
    pass


class StudioClient:
    """Minimal async client for the studio WebSocket. Keeps the latest stage and status pushed by the server."""

    def __init__(self, url: str = DEFAULT_URL):
        self.url = url
        self.stage: dict[str, Any] | None = None
        self.status: dict[str, Any] | None = None
        self.logs: list[str] = []
        self.extensions: list[dict[str, Any]] = []
        self._http: aiohttp.ClientSession | None = None
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._reader: asyncio.Task | None = None
        self._pending: dict[int, asyncio.Future] = {}
        self._rid = 0
        self._connect_lock = asyncio.Lock()

    async def connect(self) -> None:
        async with self._connect_lock:
            if self._ws is not None and not self._ws.closed:
                return
            self._http = self._http or aiohttp.ClientSession()
            try:
                self._ws = await self._http.ws_connect(self.url, max_msg_size=0, heartbeat=20)
            except aiohttp.ClientError as e:
                raise StudioError(f"Can't reach Genesis Studio at {self.url}. Is gs-studio running? ({e})") from e
            self._reader = asyncio.create_task(self._read())

    async def close(self) -> None:
        if self._ws is not None:
            await self._ws.close()
        if self._http is not None:
            await self._http.close()

    async def _read(self) -> None:
        ws = self._ws
        async for msg in ws:
            if msg.type != aiohttp.WSMsgType.TEXT:
                continue  # geometry and pose frames are for viewports
            data = json.loads(msg.data)
            kind = data.get("type")
            if kind == "reply":
                fut = self._pending.pop(data.get("rid"), None)
                if fut is not None and not fut.done():
                    if data.get("ok"):
                        fut.set_result(data.get("result"))
                    else:
                        fut.set_exception(StudioError(data.get("error", "request failed")))
            elif kind == "hello":
                self.logs = list(data.get("logs", []))[-50:]
                self.extensions = data.get("extensions", [])
            elif kind == "stage":
                self.stage = data
            elif kind == "status":
                self.status = data
            elif kind == "log":
                self.logs = (self.logs + [data["line"]])[-50:]
        for fut in self._pending.values():
            if not fut.done():
                fut.set_exception(StudioError("Connection to Genesis Studio closed"))
        self._pending.clear()

    async def request(self, op: str, timeout: float = 600, **kwargs) -> Any:
        await self.connect()
        self._rid += 1
        rid = self._rid
        fut = asyncio.get_running_loop().create_future()
        self._pending[rid] = fut
        await self._ws.send_str(json.dumps({"op": op, "rid": rid, **kwargs}))
        return await asyncio.wait_for(fut, timeout)

    async def command(self, command: str, /, **args) -> Any:
        return await self.request("command", name=command, args=args)

    async def current_stage(self) -> dict[str, Any]:
        await self.connect()
        for _ in range(100):
            if self.stage is not None:
                return self.stage
            await asyncio.sleep(0.05)
        raise StudioError("Studio did not send its stage")

    async def node(self, ref: str) -> dict[str, Any]:
        stage = (await self.current_stage())["stage"]
        for e in stage["entities"]:
            if ref in (e["id"], e["name"]):
                return e
        names = ", ".join(e["name"] for e in stage["entities"])
        raise StudioError(f"No entity {ref!r}. Entities: {names}")


def _section_target(node: dict[str, Any], section: str) -> str:
    if section not in ("morph", "material", "surface"):
        raise StudioError("section must be 'morph', 'material' or 'surface'")
    return f"{node['id']}/{section}"


def build_server(client: StudioClient):
    """The MCP tool surface. Each tool is a thin call into the studio's command bus or runtime."""
    from mcp.server.mcpserver import MCPServer

    @contextlib.asynccontextmanager
    async def lifespan(_server):
        try:
            yield {}
        finally:
            await client.close()

    server = MCPServer(
        name="genesis-studio",
        lifespan=lifespan,
        instructions=(
            "Drive a running Genesis Studio (a scene editor for the Genesis World physics simulator). "
            "Entities are referenced by name. Edits are undoable and appear live in the editor. Positions are metres, "
            "Z is up, quaternions are (w, x, y, z), Euler angles are degrees. Use describe_option_type to learn the "
            "parameters of a morph, material or settings type before setting them."
        ),
    )

    @server.tool()
    async def get_scene() -> dict:
        """The current scene: entities with their morph/material/surface parameters, scene settings, and status."""
        msg = await client.current_stage()
        st = msg["stage"]
        return {
            "project": msg.get("project"),
            "unsaved_changes": msg.get("dirty"),
            "status": client.status,
            "settings": st["settings"],
            "entities": [{k: e[k] for k in ("name", "morph", "material", "surface")} for e in st["entities"]],
        }

    @server.tool()
    async def add_entity(morph_type: str, params: dict | None = None, name: str | None = None,
                         material: dict | None = None, surface: dict | None = None) -> dict:
        """Add an entity. morph_type is a type key such as 'morphs.Box', 'morphs.URDF' or 'morphs.MJCF'.

        material/surface are optional {"type": "materials.Rigid", "params": {...}} objects.
        Example: add_entity("morphs.Box", {"size": [0.1, 0.1, 0.1], "pos": [0.5, 0, 0.05]}, name="crate").
        """
        args: dict[str, Any] = {"morph": {"type": morph_type, "params": params or {}}, "name": name}
        if material:
            args["material"] = material
        if surface:
            args["surface"] = surface
        result = await client.command("add_entity", **args)
        return {"added": (await client.current_stage())["stage"]["entities"][-1]["name"], **(result or {})}

    @server.tool()
    async def add_asset(path: str, name: str | None = None, pos: list[float] | None = None,
                        fixed: bool | None = None) -> dict:
        """Add a robot or mesh from a file: Genesis bundled assets (see list_assets) or a project-relative path.

        The morph type is picked from the extension (.urdf, .xml (MJCF), .obj/.stl/.glb, .usd*).
        """
        morph = MORPH_FOR_EXT.get(PurePosixPath(path).suffix.lower())
        if morph is None:
            raise StudioError(f"Unsupported asset type: {path}")
        params: dict[str, Any] = {"file": path}
        if pos is not None:
            params["pos"] = pos
        if fixed is not None and morph in ("morphs.URDF", "morphs.Mesh"):
            params["fixed"] = fixed
        return await add_entity(morph, params, name or PurePosixPath(path).stem)

    @server.tool()
    async def remove_entity(entity: str) -> dict:
        """Remove an entity by name."""
        node = await client.node(entity)
        return await client.command("remove_entity", id=node["id"])

    @server.tool()
    async def rename_entity(entity: str, new_name: str) -> dict:
        """Rename an entity."""
        node = await client.node(entity)
        return await client.command("rename_entity", id=node["id"], name=new_name)

    @server.tool()
    async def set_param(entity: str, section: str, key: str, value: Any, option_type: str | None = None) -> dict:
        """Set one parameter of an entity's morph, material or surface (section).

        For a material/surface the entity doesn't have yet, pass option_type (e.g. 'materials.Rigid').
        Live parameters (pose, friction) apply instantly; others rebuild the scene in a few seconds.
        """
        node = await client.node(entity)
        if section != "morph" and node.get(section) is None and option_type is None:
            option_type = {"material": "materials.Rigid", "surface": "surfaces.Default"}[section]
        return await client.command("set_param", target=_section_target(node, section), key=key, value=value,
                                    optionType=option_type)

    @server.tool()
    async def reset_param(entity: str, section: str, key: str) -> dict:
        """Reset one parameter back to the Genesis default."""
        node = await client.node(entity)
        return await client.command("set_param", target=_section_target(node, section), key=key, unset=True)

    @server.tool()
    async def set_scene_setting(group: str, key: str, value: Any) -> dict:
        """Set a scene option. group is 'sim' (gs.options.SimOptions) or 'rigid' (gs.options.RigidOptions)."""
        return await client.command("set_param", target=f"settings/{group}", key=key, value=value)

    @server.tool()
    async def move_entity(entity: str, pos: list[float], euler_deg: list[float] | None = None,
                          quat: list[float] | None = None) -> dict:
        """Place an entity's base at pos, optionally rotated by euler_deg (x, y, z degrees) or quat (w, x, y, z)."""
        node = await client.node(entity)
        target = _section_target(node, "morph")
        await client.command("set_param", target=target, key="pos", value=pos)
        if euler_deg is not None:
            await client.command("set_param", target=target, key="euler", value=euler_deg)
        elif quat is not None:
            await client.command("set_param", target=target, key="quat", value=quat)
        return {"entity": node["name"], "pos": pos}

    @server.tool()
    async def simulate(action: str) -> dict:
        """Control the simulation: 'play', 'pause', or 'stop' (stop returns to the authored scene)."""
        if action not in ("play", "pause", "stop"):
            raise StudioError("action must be play, pause or stop")
        return await client.request("control", action=action)

    @server.tool()
    async def step(n: int = 1) -> dict:
        """Advance the simulation n steps (pauses first). Returns the status, including simulated time."""
        return await client.request("control", action="step", steps=max(1, min(int(n), 100_000)))

    @server.tool()
    async def get_entity_state(entity: str) -> list:
        """Live base position, quaternion and joint positions of an entity (several for a USD stage)."""
        node = await client.node(entity)
        return await client.request("entity_state", id=node["id"])

    @server.tool()
    async def undo() -> dict | None:
        """Undo the last edit."""
        return await client.request("undo")

    @server.tool()
    async def redo() -> dict | None:
        """Redo the last undone edit."""
        return await client.request("redo")

    @server.tool()
    async def describe_option_type(type_key: str) -> dict:
        """Fields of a Genesis option type (e.g. 'morphs.URDF', 'materials.Rigid', 'options.SimOptions'):
        name, Python type, default and documentation."""
        d = await client.request("describe", type=type_key)
        props = (d.get("schema") or {}).get("properties", {})
        return {
            "type": d["type"],
            "summary": d["summary"],
            "fields": [
                {"name": k, "type": f.get("pyType", ""), "default": props.get(k, {}).get("default"),
                 "doc": f.get("doc", "")[:300]}
                for k, f in d["fields"].items()
            ],
        }

    @server.tool()
    async def list_option_types(root: str = "morphs") -> list:
        """Type keys under 'morphs', 'materials', 'surfaces' or 'options'."""
        return await client.request("list_types", root=root)

    @server.tool()
    async def list_assets(contains: str = "", limit: int = 50) -> list:
        """Asset files you can add with add_asset: Genesis bundled assets and the project's assets/ folder."""
        r = await client.request("assets")
        files = r.get("projectFiles", []) + r["files"]
        return [f for f in files if contains.lower() in f.lower()][: max(1, limit)]

    @server.tool()
    async def save_project(path: str | None = None) -> dict:
        """Save the project (a .gstudio folder). Pass path the first time, or to save elsewhere."""
        return await client.request("save", **({"path": path} if path else {}))

    @server.tool()
    async def export_python() -> str:
        """A standalone Genesis World script that rebuilds the current scene without Studio."""
        return (await client.request("export_python"))["code"]

    @server.tool()
    async def list_extensions() -> list:
        """Installed studio extensions with their ops, commands, panels and toolbar actions."""
        await client.current_stage()
        return client.extensions

    @server.tool()
    async def call_extension_op(op: str, args: dict | None = None) -> Any:
        """Call an extension op by full name, e.g. 'genesis.scene-stats/stats' (see list_extensions)."""
        if "/" not in op:
            raise StudioError("op must be '<extension id>/<op>'")
        return await client.request(op, args=args or {})

    @server.tool()
    async def run_command(name: str, args: dict | None = None) -> Any:
        """Run an undoable command by name, e.g. an extension command 'genesis.scatter.scatter' with {"count": 5}."""
        return await client.request("command", name=name, args=args or {})

    @server.tool()
    async def recent_console(lines: int = 20) -> list:
        """Recent studio console lines: every edit as the Genesis Python it corresponds to, plus errors."""
        await client.connect()
        return client.logs[-max(1, lines):]

    return server


def main(url: str = DEFAULT_URL) -> None:
    client = StudioClient(url)
    build_server(client).run("stdio")
