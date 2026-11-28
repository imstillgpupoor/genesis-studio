"""Extension, context, panels, actions and distributions: the stable SDK types."""

from __future__ import annotations

import asyncio
import inspect
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from importlib.metadata import entry_points
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from genesis_studio.core.commands import Command, register_command, unregister_command
from genesis_studio.core.stage import Stage

if TYPE_CHECKING:
    from genesis_studio.server.app import StudioSession

ENTRY_POINT_GROUP = "genesis_studio.extensions"
_ID = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")

OpHandler = Callable[[dict[str, Any]], Any] | Callable[[dict[str, Any]], Awaitable[Any]]


@dataclass(frozen=True)
class Panel:
    """A web panel. ``script`` is an ES module exporting ``mount(element, studio)``; files next to it are served too."""

    id: str
    title: str
    script: Path
    location: Literal["left", "right", "bottom"] = "right"


@dataclass(frozen=True)
class Action:
    """A toolbar button that calls one of the extension's ops (``op`` is the short name given to ``add_op``)."""

    id: str
    label: str
    op: str
    args: dict[str, Any] = field(default_factory=dict)
    tooltip: str = ""


@dataclass(frozen=True)
class Distribution:
    """Branding and composition for a product built on Genesis Studio (see ``gs-studio new-distribution``).

    ``extensions``: ids to load (None loads every installed extension). ``accent``: a CSS color for the UI accent.
    ``logo``: an SVG/PNG file shown in the toolbar. ``default_project``: opened when no project is given.
    """

    name: str
    accent: str | None = None
    logo: Path | None = None
    extensions: tuple[str, ...] | None = None
    default_project: Path | None = None
    tagline: str = ""


class Extension:
    """Subclass, set ``id`` and ``name``, and register your class under the ``genesis_studio.extensions`` entry point."""

    id: str = ""
    name: str = ""
    version: str = "0.1.0"

    def activate(self, ctx: ExtensionContext) -> None:
        """Register ops, commands, panels and actions. Called once when the studio starts."""

    def deactivate(self) -> None:
        """Called when the studio shuts down."""


class ExtensionContext:
    """What an extension can do. One per extension; all names it registers are namespaced by the extension id."""

    def __init__(self, extension: Extension, session: StudioSession):
        self.extension = extension
        self._session = session
        self.ops: dict[str, OpHandler] = {}
        self.panels: list[Panel] = []
        self.actions: list[Action] = []
        self.commands: list[str] = []
        self.listeners: dict[str, list[Callable[[Any], Any]]] = {"stage": [], "status": []}

    @property
    def id(self) -> str:
        return self.extension.id

    # --- registration ----------------------------------------------------------------------------------------------
    def add_op(self, name: str, handler: OpHandler) -> None:
        """Expose ``handler(args) -> JSON`` (sync or async) to panels as op ``"<extension id>/<name>"``."""
        self.ops[name] = handler

    def add_command(self, name: str, factory: Callable[[dict[str, Any]], Command]) -> None:
        """Register an undoable stage command, callable as ``"<extension id>.<name>"`` from panels and MCP."""
        full = f"{self.id}.{name}"
        register_command(full, factory)
        self.commands.append(full)

    def add_panel(self, panel: Panel) -> None:
        if not Path(panel.script).is_file():
            raise FileNotFoundError(f"Panel script not found: {panel.script}")
        self.panels.append(panel)

    def add_action(self, action: Action) -> None:
        self.actions.append(action)

    def on(self, event: Literal["stage", "status"], handler: Callable[[Any], Any]) -> None:
        """Call ``handler`` with the new stage (a copy) or runtime status whenever it changes."""
        self.listeners[event].append(handler)

    # --- using the studio -------------------------------------------------------------------------------------------
    @property
    def stage(self) -> Stage:
        """A copy of the current stage document."""
        return self._session.bus.stage.clone()

    async def execute(self, command: Command) -> dict[str, Any]:
        """Apply a command through the bus: validated, undoable, logged as Python, synced to the scene."""
        return await self._session.execute(command)

    async def with_scene(self, fn: Callable[[Any], Any]) -> Any:
        """*Provisional.* Run ``fn(scene)`` on the Genesis thread with the live ``gs.Scene`` and return its result."""
        rt = self._session.runtime
        return await asyncio.wrap_future(rt.submit(lambda: fn(rt.scene)))

    def log(self, text: str) -> None:
        """Write a line to the studio console."""
        self._session.log(f"# [{self.id}] {text}")

    # --- internal ----------------------------------------------------------------------------------------------------
    async def call_op(self, name: str, args: dict[str, Any]) -> Any:
        handler = self.ops.get(name)
        if handler is None:
            raise KeyError(f"Extension {self.id!r} has no op {name!r}")
        result = handler(args)
        if inspect.isawaitable(result):
            result = await result
        return result

    def manifest(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.extension.name or self.id,
            "version": self.extension.version,
            "panels": [
                {"id": p.id, "title": p.title, "location": p.location,
                 "url": f"/ext/{self.id}/{Path(p.script).name}"}
                for p in self.panels
            ],
            "actions": [{"id": a.id, "label": a.label, "op": f"{self.id}/{a.op}", "args": a.args,
                         "tooltip": a.tooltip} for a in self.actions],
            "commands": self.commands,
        }

    def asset_dirs(self) -> list[Path]:
        return sorted({Path(p.script).resolve().parent for p in self.panels})

    def dispose(self) -> None:
        for name in self.commands:
            unregister_command(name)
        self.commands.clear()


def discover(only: tuple[str, ...] | None = None) -> list[Extension]:
    """Instantiate installed extensions (entry-point group ``genesis_studio.extensions``)."""
    found: list[Extension] = []
    for ep in entry_points(group=ENTRY_POINT_GROUP):
        cls = ep.load()
        ext = cls() if isinstance(cls, type) else cls
        if only is None or ext.id in only:
            found.append(ext)
    return found


def check_extension(ext: Extension) -> None:
    if not ext.id or not _ID.match(ext.id):
        raise ValueError(f"Extension id {ext.id!r} must be lowercase letters, digits, '.', '-' or '_'")
