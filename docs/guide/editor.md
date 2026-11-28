# The editor

The workspace is made of dockable panels. Drag a tab to move it, drop it on an edge to split, or drop it on another group to tab it there. The layout is remembered per browser. **Layout** in the toolbar restores the default.

## Panels

- **Viewport.** Click an object to select it. Drag the gizmo to move it (`W`) or rotate it (`E`). `X` toggles world and local axes, and `F` frames the selection. While you drag, the scene updates live; releasing records one undoable edit.
- **Stage.** Every entity in the scene. Expand a robot to see its links.
- **Add.** Primitives, plus every URDF, MJCF, mesh and USD file in Genesis's bundled assets and your project's `assets/` folder. Clicking a file opens its import options (fixed base, scale, convexify…), taken from Genesis's own schema for that morph.
- **Inspector.** The selected entity's morph, material and surface, or the scene settings when nothing is selected. The fields are generated from Genesis's option classes, and tooltips come from Genesis's docstrings. **`live`** fields apply instantly. **⟳** fields rebuild the scene (about 1–3 s). ↺ resets a field to Genesis's default.
- **Console.** Each edit as the Genesis Python it corresponds to, plus errors.

## Simulating

| Action | Key | Behaviour |
|---|---|---|
| Play / Pause | `Space` | Steps in real time |
| Step | | One `dt` |
| Stop | `Esc` | Restores the state at the moment you pressed Play. Edits you made while playing are kept |

Structural edits made while playing (adding an entity, changing a mesh) stop the simulation and rebuild.

## Undo

`⌘Z` / `⇧⌘Z` (`Ctrl` on Linux and Windows). Every edit is undoable, including gizmo moves, inspector edits, imports, extension commands and edits made by agents over MCP.
