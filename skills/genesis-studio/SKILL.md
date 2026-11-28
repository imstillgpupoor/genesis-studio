---
name: genesis-studio
description: Build and edit Genesis World physics scenes through a running Genesis Studio (scene editor) via its MCP server. Use when the user wants to set up, modify, simulate, or export a Genesis/Genesis World robotics scene, or mentions Genesis Studio or gs-studio.
---

# Genesis Studio

Genesis Studio is a browser scene editor for the Genesis World simulator. Its MCP server (`gs-studio mcp`) exposes the
editor's command bus, so every change you make is undoable, shows in the editor live, and is logged in the studio
console as the equivalent Genesis Python.

## Setup

1. The user runs the studio: `gs-studio my_scene.gstudio` (or `gs-studio` for a new scene). Default port 8765.
2. Register the MCP server once: `claude mcp add genesis-studio -- gs-studio mcp` (add `--url ws://HOST:PORT/ws` for
   another port or machine).

If a tool reports it can't reach the studio, ask the user to start `gs-studio`.

## Working with scenes

- Start with `get_scene` to see entities, then `list_assets` to find robots (`xml/franka_emika_panda/panda.xml`,
  `urdf/go2/urdf/go2.urdf`, ...). Add them with `add_asset`; add primitives with `add_entity("morphs.Box", {...})`.
- Units are metres, Z is up, quaternions are (w, x, y, z), Euler angles are degrees.
- Before setting unfamiliar parameters, call `describe_option_type` (e.g. `morphs.URDF`, `materials.Rigid`,
  `options.SimOptions`). Parameter names are Genesis's own.
- Pose and friction edits are live. Other edits rebuild the scene in about 1–3 s; that's expected.
- Verify physically: `step(n)` then `get_entity_state(entity)`. `simulate("stop")` returns to the authored scene.
- Robots without a controller go limp under gravity when simulated; that's Genesis behaviour, not a bug.
- `undo` reverts your last edit. `save_project(path)` writes a `.gstudio` folder; `export_python()` returns a
  standalone Genesis script that rebuilds the scene without Studio.
- `recent_console` shows what each edit was in Genesis Python, plus errors.
