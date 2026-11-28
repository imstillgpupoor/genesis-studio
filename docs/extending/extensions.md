# Extensions

An extension is a pip package with a class registered under the `genesis_studio.extensions` entry point. It uses only the **stable** API exported from `genesis_studio.sdk` (SDK 1.0: changes follow SemVer, and deprecations are announced at least two minor releases ahead). Names whose docstring says *provisional* may still change.

```bash
gs-studio new-extension "acme tools"
pip install -e "acme-tools[dev]"   # registering the entry point is what makes the studio load it
pytest acme-tools                  # the template ships a working test
gs-studio
```

## Anatomy

```python
from pathlib import Path
from genesis_studio.sdk import Action, AddEntity, EntityNode, Extension, OptionRef, Panel


def add_marker(args):
    pos = args.get("pos", [0.5, 0, 0.3])
    return AddEntity(EntityNode(name="marker", morph=OptionRef(type="morphs.Sphere", params={"radius": 0.02, "pos": pos})))


class AcmeTools(Extension):
    id = "acme.tools"          # lowercase; namespaces everything you register
    name = "Acme tools"
    version = "0.1.0"

    def activate(self, ctx):
        ctx.add_op("summary", lambda args: {"entities": [e.name for e in ctx.stage.entities]})
        ctx.add_command("add_marker", add_marker)      # "acme.tools.add_marker": undoable, logged as Python

        async def drop(args):
            return await ctx.execute(add_marker(args))

        ctx.add_op("drop_marker", drop)
        ctx.add_action(Action(id="marker", label="Marker", op="drop_marker"))
        ctx.add_panel(Panel(id="main", title="Acme", script=Path(__file__).parent / "panel.js"))
```

```toml
[project.entry-points."genesis_studio.extensions"]
acme_tools = "acme_tools:AcmeTools"
```

## `ExtensionContext`

| Member | |
|---|---|
| `add_op(name, fn)` | `fn(args) -> JSON` (sync or async). Called from panels as `studio.call(name)`, or as `"<id>/<name>"` from anywhere (including MCP's `call_extension_op`) |
| `add_command(name, factory)` | `factory(args) -> Command`, registered as `"<id>.<name>"`. Usable from panels, the protocol and MCP's `run_command` |
| `add_panel(Panel)` | A web panel docked `left`, `right` or `bottom` (see [Web panels](web-panels.md)) |
| `add_action(Action)` | A toolbar button that calls one of your ops |
| `on("stage" / "status", fn)` | Called when the document or the runtime status changes |
| `stage` | A copy of the current stage |
| `await execute(command)` | Apply a command through the bus: validated, undoable, synced to the scene |
| `await with_scene(fn)` | *Provisional.* Run `fn(scene)` on the Genesis thread with the live `gs.Scene` |
| `log(text)` | Write to the studio console |

Compose edits with the core commands (`AddEntity`, `RemoveEntity`, `SetParam`, `SetTransform`, `RenameEntity`), and wrap several in a `Macro` so they undo as one step. See `genesis_studio/ext/scatter`.

## Testing

```python
from genesis_studio.sdk.testing import ExtensionHarness

async with ExtensionHarness(AcmeTools()) as studio:
    await studio.call("acme.tools/drop_marker", pos=[0.4, 0, 0.2])
    assert studio.stage["entities"][-1]["name"] == "marker"
    await studio.request("undo")
    assert "export function mount" in await studio.fetch("/ext/acme.tools/panel.js")
```

The harness runs your extension against a real headless studio with Genesis on CPU.

## Reference extensions

Both ship with Genesis Studio and use only the public SDK:

- `genesis.scene-stats` (`genesis_studio/ext/scene_stats`): a panel plus an op that reads the live scene through `with_scene`.
- `genesis.scatter` (`genesis_studio/ext/scatter`): a command built from a `Macro` of `AddEntity`s, plus a toolbar action.

A broken extension (an exception in `activate`, an invalid id) is reported in the console and skipped. The studio keeps running.
