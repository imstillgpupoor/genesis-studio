"""Command bus: every stage edit is an undoable command that can print itself as Genesis Python.

UI actions, scripts, and (later) MCP tools and extensions all edit the stage through ``CommandBus.execute``.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from genesis_studio.core import codegen
from genesis_studio.core.stage import EntityNode, OptionRef, Stage, instantiate

# Parameters the runtime can change on a built scene without a rebuild (see docs/phase0-findings.md, S4).
LIVE_PARAMS = {
    ("morph", "pos"): "set_pos",
    ("morph", "quat"): "set_quat",
    ("morph", "euler"): "set_quat",
    ("material", "friction"): "set_friction",
}

_MISSING = object()


def _snapshot(params: dict[str, Any], key: str) -> Any:
    """Deep copy of ``params[key]``, or the ``_MISSING`` sentinel itself (deepcopy would clone the sentinel)."""
    return copy.deepcopy(params[key]) if key in params else _MISSING


class CommandError(Exception):
    pass


class Command:
    label = "command"

    def do(self, stage: Stage) -> None:
        raise NotImplementedError

    def undo(self, stage: Stage) -> None:
        raise NotImplementedError

    def to_python(self, stage: Stage) -> str:
        return f"# {self.label}"

    def touched(self) -> list[str]:
        """Entity ids this command changes (used for validation)."""
        return []


@dataclass
class AddEntity(Command):
    node: EntityNode
    index: int | None = None
    label = "Add entity"

    def do(self, stage):
        if any(e.id == self.node.id for e in stage.entities):
            raise CommandError(f"Entity id {self.node.id} already exists")
        self.node.name = stage.unique_name(self.node.name)
        idx = len(stage.entities) if self.index is None else self.index
        stage.entities.insert(idx, copy.deepcopy(self.node))
        self.label = f"Add {self.node.name}"

    def undo(self, stage):
        stage.entities.pop(stage.index_of(self.node.id))

    def to_python(self, stage):
        return f"{codegen.entity_var(self.node)} = {codegen.add_entity_call(self.node)}"

    def touched(self):
        return [self.node.id]


@dataclass
class RemoveEntity(Command):
    node_id: str
    _removed: EntityNode | None = None
    _index: int = 0
    label = "Remove entity"

    def do(self, stage):
        self._index = stage.index_of(self.node_id)
        self._removed = stage.entities.pop(self._index)
        self.label = f"Remove {self._removed.name}"

    def undo(self, stage):
        stage.entities.insert(self._index, self._removed)

    def to_python(self, stage):
        return f"# removed {self._removed.name!r}; the scene is rebuilt without it"


@dataclass
class RenameEntity(Command):
    node_id: str
    name: str
    _old: str = ""
    label = "Rename"

    def do(self, stage):
        node = stage.entity(self.node_id)
        self._old = node.name
        node.name = stage.unique_name(self.name, exclude_id=self.node_id)
        self.label = f"Rename {self._old} → {node.name}"

    def undo(self, stage):
        stage.entity(self.node_id).name = self._old

    def to_python(self, stage):
        return f"# renamed {self._old!r} -> {stage.entity(self.node_id).name!r}"

    def touched(self):
        return [self.node_id]


@dataclass
class SetParam(Command):
    """Set (or with ``value=None`` and ``unset=True``, clear back to default) one option parameter.

    ``target`` is ``"<entity id>/<morph|material|surface>"`` or ``"settings/<sim|rigid>"``.
    """

    target: str
    key: str
    value: Any = None
    unset: bool = False
    option_type: str | None = None  # needed to create a missing material/surface section
    _old: Any = field(default=_MISSING, repr=False)
    _created_section: bool = False
    label = "Set parameter"

    def _ref(self, stage: Stage, create: bool) -> OptionRef:
        owner, section = self.target.split("/", 1)
        if owner == "settings":
            return stage.setting(section)
        node = stage.entity(owner)
        ref = node.section(section)
        if ref is None:
            if not create:
                raise CommandError(f"{node.name} has no {section}")
            if not self.option_type:
                raise CommandError(f"Setting {section}.{self.key} on {node.name} needs option_type")
            ref = OptionRef(type=self.option_type)
            setattr(node, section, ref)
            self._created_section = True
        return ref

    def do(self, stage):
        ref = self._ref(stage, create=True)
        self._old = _snapshot(ref.params, self.key)
        if self.unset:
            ref.params.pop(self.key, None)
        else:
            ref.params[self.key] = copy.deepcopy(self.value)
            # Genesis rejects euler and quat together; the newer one wins.
            if self.target.endswith("/morph") and self.key in ("euler", "quat"):
                ref.params.pop("quat" if self.key == "euler" else "euler", None)
        self.label = f"Set {self._describe(stage)}"

    def undo(self, stage):
        owner, section = self.target.split("/", 1)
        if self._created_section:
            setattr(stage.entity(owner), section, None)
            return
        ref = self._ref(stage, create=False)
        if self._old is _MISSING:
            ref.params.pop(self.key, None)
        else:
            ref.params[self.key] = copy.deepcopy(self._old)

    def _describe(self, stage):
        owner, section = self.target.split("/", 1)
        who = "scene" if owner == "settings" else stage.entity(owner).name
        return f"{who}.{section}.{self.key}"

    def to_python(self, stage):
        owner, section = self.target.split("/", 1)
        value = "default" if self.unset else codegen.py_value(self.value)
        if owner != "settings":
            node = stage.entity(owner)
            setter = LIVE_PARAMS.get((section, self.key))
            if setter and not self.unset and setter != "set_quat":
                return f"{codegen.entity_var(node)}.{setter}({value})"
        return f"# {self._describe(stage)} = {value}  (rebuilds the scene)"

    def touched(self):
        owner = self.target.split("/", 1)[0]
        return [] if owner == "settings" else [owner]


@dataclass
class SetTransform(Command):
    """Move an entity: sets morph ``pos`` and ``quat`` (wxyz) and drops ``euler``."""

    node_id: str
    pos: list[float]
    quat: list[float]
    _old: dict[str, Any] = field(default_factory=dict, repr=False)
    label = "Move"

    def do(self, stage):
        node = stage.entity(self.node_id)
        p = node.morph.params
        self._old = {k: _snapshot(p, k) for k in ("pos", "quat", "euler")}
        p["pos"] = [float(v) for v in self.pos]
        p["quat"] = [float(v) for v in self.quat]
        p.pop("euler", None)
        self.label = f"Move {node.name}"

    def undo(self, stage):
        p = stage.entity(self.node_id).morph.params
        for k, v in self._old.items():
            if v is _MISSING:
                p.pop(k, None)
            else:
                p[k] = v

    def to_python(self, stage):
        var = codegen.entity_var(stage.entity(self.node_id))
        return f"{var}.set_pos({codegen.py_value(self.pos)}); {var}.set_quat({codegen.py_value(self.quat)})"

    def touched(self):
        return [self.node_id]


@dataclass
class Macro(Command):
    """Several commands applied, undone and redone as one step (e.g. an extension's "scatter 10 boxes")."""

    commands: list[Command]
    label: str = "Edit"

    def do(self, stage):
        done = []
        try:
            for c in self.commands:
                c.do(stage)
                done.append(c)
        except Exception:
            for c in reversed(done):
                c.undo(stage)
            raise

    def undo(self, stage):
        for c in reversed(self.commands):
            c.undo(stage)

    def to_python(self, stage):
        return "\n".join(c.to_python(stage) for c in self.commands)

    def touched(self):
        return [i for c in self.commands for i in c.touched()]


def validate(stage: Stage, node_ids: list[str]) -> None:
    """Instantiate the Genesis options of the touched entities and settings so invalid edits fail fast."""
    for key in list(stage.settings):
        instantiate(stage.settings[key])
    for nid in node_ids:
        node = stage.entity(nid)
        for section in ("morph", "material", "surface"):
            instantiate(node.section(section))


@dataclass
class HistoryEntry:
    command: Command
    python: str


class CommandBus:
    def __init__(self, stage: Stage, limit: int = 500):
        self.stage = stage
        self.undo_stack: list[HistoryEntry] = []
        self.redo_stack: list[HistoryEntry] = []
        self.limit = limit
        self.listeners: list[Callable[[str, HistoryEntry], None]] = []
        self.revision = 0  # bumps on every change; compare with a saved revision to know if the stage is dirty

    def _validated(self, cmd: Command, apply: Callable[[], None], revert: Callable[[], None]) -> None:
        apply()
        try:
            validate(self.stage, [i for i in cmd.touched() if any(e.id == i for e in self.stage.entities)])
        except Exception as e:
            revert()
            msg = str(e).strip().splitlines()
            raise CommandError(msg[-1] if msg else type(e).__name__) from e

    def execute(self, cmd: Command) -> HistoryEntry:
        self._validated(cmd, lambda: cmd.do(self.stage), lambda: cmd.undo(self.stage))
        entry = HistoryEntry(cmd, cmd.to_python(self.stage))
        self.undo_stack.append(entry)
        del self.undo_stack[: -self.limit]
        self.redo_stack.clear()
        self.revision += 1
        self._emit("execute", entry)
        return entry

    def undo(self) -> HistoryEntry | None:
        if not self.undo_stack:
            return None
        entry = self.undo_stack.pop()
        entry.command.undo(self.stage)
        self.redo_stack.append(entry)
        self.revision += 1
        self._emit("undo", entry)
        return entry

    def redo(self) -> HistoryEntry | None:
        if not self.redo_stack:
            return None
        entry = self.redo_stack.pop()
        entry.command.do(self.stage)
        self.undo_stack.append(entry)
        self.revision += 1
        self._emit("redo", entry)
        return entry

    def discard_last(self) -> None:
        """Revert and forget the most recent command (used when the runtime rejects it)."""
        if self.undo_stack:
            entry = self.undo_stack.pop()
            entry.command.undo(self.stage)
            self.revision += 1

    def history(self) -> dict[str, Any]:
        return {
            "canUndo": bool(self.undo_stack),
            "canRedo": bool(self.redo_stack),
            "undoLabel": self.undo_stack[-1].command.label if self.undo_stack else None,
            "redoLabel": self.redo_stack[-1].command.label if self.redo_stack else None,
        }

    def _emit(self, kind: str, entry: HistoryEntry) -> None:
        for fn in self.listeners:
            fn(kind, entry)


# Commands contributed by extensions: name -> factory(args) -> Command.
COMMAND_FACTORIES: dict[str, Callable[[dict[str, Any]], Command]] = {}


def register_command(name: str, factory: Callable[[dict[str, Any]], Command]) -> None:
    if name in COMMAND_FACTORIES or name in BUILTIN_COMMANDS:
        raise CommandError(f"Command {name!r} is already registered")
    COMMAND_FACTORIES[name] = factory


def unregister_command(name: str) -> None:
    COMMAND_FACTORIES.pop(name, None)


BUILTIN_COMMANDS = ("add_entity", "remove_entity", "rename_entity", "set_param", "set_transform", "macro")


def command_from_json(name: str, args: dict[str, Any]) -> Command:
    """Wire format -> Command. The single place the UI, MCP and extensions name commands."""
    if name in COMMAND_FACTORIES:
        return COMMAND_FACTORIES[name](args)
    if name == "macro":
        cmds = [command_from_json(c["name"], c.get("args", {})) for c in args["commands"]]
        return Macro(cmds, args.get("label", "Edit"))
    if name == "add_entity":
        node = EntityNode(
            name=args.get("name") or args["morph"]["type"].split(".")[-1].lower(),
            morph=OptionRef(**args["morph"]),
            material=OptionRef(**args["material"]) if args.get("material") else None,
            surface=OptionRef(**args["surface"]) if args.get("surface") else None,
        )
        return AddEntity(node)
    if name == "remove_entity":
        return RemoveEntity(args["id"])
    if name == "rename_entity":
        return RenameEntity(args["id"], args["name"])
    if name == "set_param":
        return SetParam(args["target"], args["key"], args.get("value"), bool(args.get("unset")), args.get("optionType"))
    if name == "set_transform":
        return SetTransform(args["id"], list(args["pos"]), list(args["quat"]))
    raise CommandError(f"Unknown command {name!r}")
