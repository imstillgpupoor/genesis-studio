# Getting started

## Install from source

You need Python 3.12–3.14, Node 20+, and [uv](https://docs.astral.sh/uv/).

```bash
uv venv -p 3.12 .venv
uv pip install torch      # Genesis needs PyTorch; pick the CPU/CUDA build you want
uv pip install -e ".[dev]"
(cd web && npm install && npm run build)
```

On a headless Linux machine (a server, a container, CI), Genesis needs EGL for its offscreen OpenGL context: `sudo apt-get install libegl1 libegl-mesa0 libgl1`. Otherwise it stops with "EGL is required to create an offscreen OpenGL context".

The `dev` extra includes USD support (`usd-core`), the MCP SDK and the test tools. A plain install needs only `genesis-studio`. Add `genesis-studio[usd]` for USD stages and `genesis-studio[mcp]` for the agent server.

## Open a sample

```bash
.venv/bin/gs-studio examples/franka_cubes.gstudio
```

Your browser opens the editor. The first build on a machine compiles Genesis kernels and can take up to a minute. After that, rebuilds take one to three seconds.

| Sample | Shows |
|---|---|
| `examples/tiago_dual.gstudio` (+ `tiago_dual_demo.py`) | A mobile bimanual robot (PAL TIAGo Dual) driven by a scripted control loop in attach mode |
| `examples/franka_cubes.gstudio` | MJCF robot, materials and surface colors |
| `examples/ur5e_tabletop.gstudio` | Fixed table, a mesh (with automatic convex decomposition), a cylinder |
| `examples/go2_quadruped.gstudio` | A URDF quadruped and a smaller time step |
| `examples/usd_crates.gstudio` | A USD stage loaded from the project's own `assets/` folder |
| `examples/attach_demo.py` | Attach mode on a script with its own control loop |

## Useful flags

| Flag | Meaning |
|---|---|
| `--backend gpu` | Use CUDA or Metal (default `cpu`) |
| `--port 8765` / `--host 0.0.0.0` | Where to serve |
| `--no-browser` | On a remote machine. Forward the port with `ssh -L 8765:localhost:8765 host` |
| `--no-extensions` | Start without installed extensions |

## Run the tests

```bash
.venv/bin/python -m pytest
```

The tests build real Genesis scenes on the CPU backend, including end-to-end WebSocket, attach-mode, MCP and extension tests.
