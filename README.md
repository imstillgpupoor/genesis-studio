# Genesis Studio

**The open-source studio and scene editor for [Genesis World](https://github.com/Genesis-Embodied-AI/genesis-world). Start here to build your own Isaac Sim alternative.**

> **Status: early development (P1, milestone 1).** The editor core works from source: stage tree, inspector, gizmos, undo/redo, play/stop, save, and Python export. It is not on PyPI yet. See [PLAN.md](PLAN.md) for the roadmap.

Genesis World gives you a fast, differentiable, multiphysics simulator with a Python API. Genesis Studio adds the editor that has been missing: import a robot, lay out a scene, press Play, tune it, record it. Every click is also a line of Python you can keep.

## Try it from source

Needs Python 3.12–3.14, Node 20+, and [uv](https://docs.astral.sh/uv/). The `dev` extra includes USD and MCP support.

```bash
uv venv -p 3.12 .venv
uv pip install torch      # Genesis needs PyTorch; pick the CPU/CUDA build you want
uv pip install -e ".[dev]"
```

```bash
(cd web && npm install && npm run build)
```

```bash
.venv/bin/gs-studio examples/franka_cubes.gstudio
```

This opens the editor in your browser (add `--no-browser` on a remote machine and forward the port; `--backend gpu` for CUDA/Metal). The first build on a machine compiles Genesis kernels and takes up to a minute; later builds take a couple of seconds.

What works today:
- Add robots and objects from Genesis's bundled assets (URDF, MJCF, meshes) or primitives.
- Select in the viewport or tree. Move and rotate with the gizmo (`W`/`E`, `X` for world/local, `F` to focus).
- Edit any Genesis option in an inspector generated from Genesis's own schemas. Fields marked `live` apply instantly. Others rebuild the scene in about 1–3 s.
- Play, pause, step, and stop (`Space`, `Esc`). Stop returns to the authored state. Undo/redo with `⌘Z`/`⇧⌘Z`.
- Save to a `.gstudio` folder, or **Export .py** for a standalone Genesis script that rebuilds the same scene.
- Load USD stages (`scene.add_stage`), from Genesis assets or the project's own `assets/` folder (see `examples/usd_crates.gstudio`).
- Arrange the workspace: every panel is dockable (drag tabs to split or regroup), and the layout is remembered.
- Import options (fixed base, scale, convexify…) come from each format's Genesis schema.

- Two themes from one token set: **Cyanotype** (dark, default) and **Vellum** (light). See the [design system](docs/design-system.md).

Full docs: `.venv/bin/mkdocs serve`, then open http://127.0.0.1:8000 (sources in `docs/`).

### Attach to your own script

Keep your training or control loop and add one line after `scene.build()`:

```python
studio = genesis_studio.attach(scene)   # prints a URL; edits, Pause and Step apply inside scene.step()
```

The studio shows the live scene. You can pause, step and reset the script's simulation, move objects, and save a `.gstudio` snapshot to edit fully later. See `examples/attach_demo.py`.

### Let an agent drive it (MCP)

`gs-studio mcp` is an MCP server that talks to a running studio, so agents edit through the same undoable command bus you do, and you watch the changes happen in the editor:

```bash
claude mcp add genesis-studio -- gs-studio mcp
```

It exposes 23 tools, including `get_scene`, `add_asset`, `set_param`, `move_entity`, `step`, `get_entity_state` and `export_python`. A Claude Code skill is in `skills/genesis-studio/`.

### Extend it, or ship your own sim on top

Extensions are pip packages that register under the `genesis_studio.extensions` entry point. They can add ops, undoable commands, web panels and toolbar actions, using only the stable `genesis_studio.sdk` API:

```bash
gs-studio new-extension "acme tools"        # template with an op, a command, a panel, an action and a test
```

```bash
gs-studio new-distribution "acme sim"       # your own branded app: name, accent, logo, chosen extensions
```

Two reference extensions ship in the box and use only the public SDK: **Scene stats** (a panel) and **Scatter** (a toolbar action that adds objects in one undo step). Test an extension with `genesis_studio.sdk.testing.ExtensionHarness`, which runs it against a real headless studio.

### Development

```bash
.venv/bin/python -m pytest
```

For hot-reloading UI work, run `.venv/bin/gs-studio --no-browser --port 8765` and `npm run dev` in `web/`, then open http://localhost:5173.

## What it will be

- **An entrypoint into simulation.** A stage tree, inspector, gizmos, play/step/stop, and importers for URDF, MJCF, USD, and meshes. The GUI comes first, and Python is always there: every edit shows up as `gs` code, and any project exports to a plain script.
- **Attach mode.** `genesis_studio.attach(scene)` puts the studio on top of the training script you already have.
- **A foundation for your own product.** A stable extension SDK (Python + web) and **distributions**: ship `your-sim` as Genesis Studio core plus your own extensions, branding, and layout, with no fork required.
- **What Genesis does best.** Multiphysics authoring (rigid, MPM, SPH, PBD, FEM), differentiable tools (gradient-based system identification, trajectory optimization), views over thousands of batched envs, and bit-exact replay.
- **Remote-first.** The UI runs in a browser, the GPU can be anywhere, and it works on macOS (Metal).

The roadmap follows NVIDIA Isaac Sim's feature set area by area. See the [parity matrix](PLAN.md#5-parity-matrix-isaac-sim-62--genesis-studio). Tracks marked **Open** are designed for community and partner teams to own.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) (DCO sign-off, no CLA), the [Code of Conduct](CODE_OF_CONDUCT.md) and [SECURITY.md](SECURITY.md). Open tracks in the [parity matrix](PLAN.md#5-parity-matrix-isaac-sim-62--genesis-studio) are good places to start.

## License

[Apache-2.0](LICENSE), the same license as genesis-world.

Genesis Studio is an independent project. It is not affiliated with or endorsed by Genesis AI or NVIDIA. "Isaac Sim" is a trademark of NVIDIA Corporation and is used here only for comparison.
