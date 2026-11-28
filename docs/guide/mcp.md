# Agents (MCP)

`gs-studio mcp` is a [Model Context Protocol](https://modelcontextprotocol.io) server that drives a **running** studio. It talks to the studio over the same WebSocket as the browser. As a result, agent edits are undoable, logged in the console as Genesis Python, and appear live for anyone watching the editor.

```bash
gs-studio examples/franka_cubes.gstudio            # the studio
claude mcp add genesis-studio -- gs-studio mcp     # once, for Claude Code
```

Use `--url ws://HOST:PORT/ws` for another port or machine. A Claude Code skill with working conventions is in `skills/genesis-studio/SKILL.md`.

## Tools

| Tool | Does |
|---|---|
| `get_scene` | Entities with their parameters, scene settings, status |
| `add_asset(path, name?, pos?, fixed?)` | Add a URDF / MJCF / mesh / USD file. The type is picked from the extension |
| `add_entity(morph_type, params, name?, material?, surface?)` | Add any morph, e.g. `morphs.Box` |
| `remove_entity`, `rename_entity` | |
| `set_param(entity, section, key, value)`, `reset_param` | Edit the morph, material or surface |
| `set_scene_setting(group, key, value)` | `sim` or `rigid` options |
| `move_entity(entity, pos, euler_deg? / quat?)` | Place an entity |
| `simulate(play / pause / stop)`, `step(n)` | Run the simulation |
| `get_entity_state(entity)` | Live base pose and joint positions |
| `undo`, `redo` | |
| `describe_option_type(type_key)` | Fields, types, defaults and docs of a Genesis option class |
| `list_option_types(root)`, `list_assets(contains)` | Discovery |
| `save_project(path?)`, `export_python()` | Output |
| `list_extensions`, `call_extension_op`, `run_command` | Use installed extensions |
| `recent_console` | What each edit was in Genesis Python |

Conventions: metres, Z up, quaternions `(w, x, y, z)`, Euler angles in degrees.
