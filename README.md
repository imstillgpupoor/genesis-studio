# Genesis Studio

**The open-source studio and scene editor for [Genesis World](https://github.com/Genesis-Embodied-AI/genesis-world). Start here to build your own Isaac Sim alternative.**

[![CI](https://github.com/imstillgpupoor/genesis-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/imstillgpupoor/genesis-studio/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

![TIAGo Dual, a mobile bimanual robot, driving to a bench and reaching with both arms in Genesis Studio](docs/media/tiago-dual-demo.gif)

<sub>PAL Robotics' TIAGo Dual, controlled by a plain Genesis loop (`examples/tiago_dual_demo.py`) with the studio attached. Recorded in real time with `scripts/capture_demo.py`.</sub>

Genesis World gives you a fast, differentiable, multiphysics simulator with a Python API. Genesis Studio adds the editor around it: import a robot, lay out a scene, press Play, tune it, and keep going in Python. Every click is also a line of Genesis code.

> **Status: pre-release (`0.1.0.dev0`).** The editor core, attach mode, agent (MCP) server, extension SDK and design system all work and are tested. It's been run on macOS (CPU and Metal); CUDA/Linux hasn't been validated yet, and it isn't on PyPI. See [PLAN.md](PLAN.md) for the roadmap.

## Quick start

You need Python 3.12–3.14, Node 20+, and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/imstillgpupoor/genesis-studio && cd genesis-studio
```

```bash
uv venv -p 3.12 .venv && uv pip install torch && uv pip install -e ".[dev]"
```

Genesis needs PyTorch but leaves the build to you; pick the CPU or CUDA wheel you want. The `dev` extra adds USD, MCP and the test tools. On a headless Linux box, also install EGL: `sudo apt-get install libegl1 libegl-mesa0 libgl1`.

```bash
(cd web && npm install && npm run build)
```

```bash
.venv/bin/gs-studio examples/franka_cubes.gstudio
```

The editor opens in your browser. On a remote machine, add `--no-browser` and forward the port (`ssh -L 8765:localhost:8765 host`); use `--backend gpu` for CUDA or Metal. The first build on a machine compiles Genesis kernels and can take a minute; later builds take a couple of seconds.

To see the robot in the GIF above:

```bash
.venv/bin/python examples/tiago_dual_demo.py
```

## What you can do

| | |
|---|---|
| ![Cyanotype theme](docs/media/studio-cyanotype.png) | ![Vellum theme](docs/media/studio-vellum.png) |

**Build scenes**
- Add robots and objects from Genesis's bundled assets or your project's `assets/` folder: URDF, MJCF, meshes, and USD stages. Import options (fixed base, scale, convexify, …) come from each format's Genesis schema.
- Select in the viewport or the stage tree; move and rotate with the gizmo. Keys: `W`/`E` move/rotate, `X` world/local, `F` frame, `1`/`3`/`7`/`0` front/side/top/perspective.
- Edit any Genesis option in an inspector generated from Genesis's own option classes, with Genesis's docstrings as tooltips. Fields marked **live** apply instantly; others rebuild the scene in about 1–3 s.
- Undo and redo everything (`⌘Z` / `⇧⌘Z`). Dock panels however you like; the layout is remembered.

**Simulate**
- Play, pause, step and stop (`Space`, `Esc`). Stop returns to the authored scene, keeping edits you made while it ran. The status bar shows the real-time factor.

**Keep it in Python**
- The console shows every edit as the Genesis Python it corresponds to. **Export .py** writes a standalone script that rebuilds the scene with plain Genesis (a test checks it matches).
- Use a scene you built in the studio from your own code:

  ```python
  scene, entities = genesis_studio.load_project("examples/tiago_dual.gstudio")
  scene.build(n_envs=1024)
  ```

- Or attach the studio to the script you already have:

  ```python
  studio = genesis_studio.attach(scene)   # edits, Pause and Step apply inside your scene.step()
  ```

**Let an agent drive it**
- `gs-studio mcp` is an MCP server (23 tools) that drives a running studio through the same undoable command bus you use, so you watch its edits happen live. Register it with `claude mcp add genesis-studio -- gs-studio mcp`; a Claude Code skill is in `skills/genesis-studio/`.

**Extend it, or ship your own simulator**
- `gs-studio new-extension "acme tools"` scaffolds an extension: ops, undoable commands, web panels and toolbar actions on the stable `genesis_studio.sdk` API, with a test harness.
- `gs-studio new-distribution "acme sim"` scaffolds your own branded app (name, accent colour, logo, chosen extensions) with no fork.

## Examples

| | |
|---|---|
| `examples/tiago_dual.gstudio` + `tiago_dual_demo.py` | Mobile bimanual robot (PAL TIAGo Dual, from MuJoCo Menagerie, Apache-2.0) with a scripted drive, reach and wave in attach mode |
| `examples/franka_cubes.gstudio` | Franka arm, materials and colours |
| `examples/ur5e_tabletop.gstudio` | UR5e, a fixed table, a mesh with automatic convex decomposition |
| `examples/go2_quadruped.gstudio` | Unitree Go2 (URDF) |
| `examples/usd_crates.gstudio` | A USD stage loaded from the project's own `assets/` folder |
| `examples/attach_demo.py` | Attach mode on a minimal control loop |

## Docs

`.venv/bin/mkdocs serve`, then open http://127.0.0.1:8000. Sources are in [`docs/`](docs/): getting started, the editor, projects and export, attach mode, MCP, extensions, web panels, distributions, architecture, and the [design system](docs/design-system.md).

## Roadmap

Genesis Studio follows NVIDIA Isaac Sim's feature set area by area. The [parity matrix](PLAN.md#5-parity-matrix-isaac-sim-62--genesis-studio) marks what the core team builds and which tracks are **Open** for community and partner teams. Next up: robotics tooling (joint inspector, IK poser, gain tuner), multiphysics authoring (MPM, SPH, FEM, PBD), sensors and rendering, synthetic data, learning, and ROS 2.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) (DCO sign-off, no CLA), the [Code of Conduct](CODE_OF_CONDUCT.md) and [SECURITY.md](SECURITY.md). Run the tests with `.venv/bin/python -m pytest`.

## License

[Apache-2.0](LICENSE), the same license as genesis-world. Third-party assets keep their own licenses; see each example's `assets/` folder (e.g. [the TIAGo Dual notice](examples/tiago_dual.gstudio/assets/NOTICE.md)).

Genesis Studio is an independent project. It is not affiliated with or endorsed by Genesis AI, NVIDIA, PAL Robotics or Google DeepMind. "Isaac Sim" is a trademark of NVIDIA Corporation and is used here only for comparison.
