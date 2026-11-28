"""__TITLE__: a Genesis Studio extension."""

from __future__ import annotations

from pathlib import Path

from genesis_studio.sdk import Action, AddEntity, EntityNode, Extension, ExtensionContext, OptionRef, Panel


def add_marker(args: dict) -> AddEntity:
    """An undoable command: drop a small marker sphere at ``pos``."""
    pos = list(args.get("pos", [0.5, 0.0, 0.3]))
    return AddEntity(EntityNode(name="marker", morph=OptionRef(type="morphs.Sphere", params={"radius": 0.02, "pos": pos})))


class __CLASS__(Extension):
    id = "__EXT_ID__"
    name = "__TITLE__"
    version = "0.1.0"

    def activate(self, ctx: ExtensionContext) -> None:
        # Ops are called from your panel (studio.call("summary")) and are namespaced as "__EXT_ID__/summary".
        ctx.add_op("summary", lambda args: {
            "entities": [e.name for e in ctx.stage.entities],
            "greeting": f"Hello from {self.name}",
        })

        # Commands go through the studio's command bus: validated, undoable, and logged as Genesis Python.
        ctx.add_command("add_marker", add_marker)

        async def drop_marker(args):
            return await ctx.execute(add_marker(args))

        ctx.add_op("drop_marker", drop_marker)
        ctx.add_action(Action(id="marker", label="Marker", op="drop_marker", tooltip="Drop a marker sphere"))
        ctx.add_panel(Panel(id="main", title="__TITLE__", script=Path(__file__).parent / "panel.js"))
