# Phase 0 findings

Run on 2026-11-27 against **genesis-world 1.5.0** (torch 2.15.0, Python 3.12). The machine was an Apple M5 with 32 GB, macOS 27.2.1, using the Metal (`gs.gpu`) and CPU backends. Scripts are in [`spikes/`](../spikes). CUDA/Linux was **not** tested.

## Summary

| # | Question | Verdict | Impact on the plan |
|---|---|---|---|
| S1 | Option classes introspectable? | ✅ Yes. 220 of 225 classes produce a JSON schema | Schema-generated inspector confirmed. Need a docstring parser and 5 custom widgets |
| S2 | What does `gs.InteractiveScene` do? | ✅ A viewer-agnostic edit controller | Build Studio's Session on it, not beside it |
| S3 | Build latency | ⚠️ 1.9–2.8 s warm, 24–44 s cold | Warm budget met. Cold first-run compile needs UX and a warmup command |
| S4 | Settable after build? | ✅ Every setter tested works without a rebuild | Two latency classes: live (<10 ms) vs. apply-on-release (70–960 ms) |
| S5 | Per-frame host transfer | ✅ Cheap | Client-rendered viewport confirmed. Stream selected envs only |
| S6 | Renderers by platform | ⚠️ macOS has the rasterizer only | Photoreal render viewport is Linux/Windows only |
| S7 | `.gscene` as interchange | ⚠️ Export format only | Keep `stage.json` as the project format |
| S8 | Attach-mode hooks | ✅ `register_pre_step_callback` (read, not prototyped) | Attach mode is feasible without the native viewer |
| S9 | `gs` CLI extensible? | ❌ Hardcoded subcommands | Ship our own `gs-studio` entry point. Upstream PR candidate |
| — | WS → three.js prototype | ✅ Works end to end | Architecture §4.4 validated |

## Details

### S1: Schema introspection
- All `gs.options.*` classes inherit from `pydantic.BaseModel` (`strict=True, extra="forbid"`). Collected by walking `Options.__subclasses__()`: 225 classes, 2,406 fields.
- `model_json_schema()` works for 220 of them, with types, defaults, min/max bounds (e.g. `Rigid.friction` is in [0.01, 5.0]), and fixed-length tuples. Dump and re-validate round-trips exactly.
- **5 classes fail** because they hold callables or custom validators: `materials.Hybrid`, `entities.Hybrid`, `morphs.Terrain`, `textures.ImageTexture`, `textures.DynamicTexture`. They need hand-written inspector widgets.
- **No field has a pydantic `description`** (0 of 2,406). Field docs live in numpydoc `Parameters` sections of each class docstring, so the inspector needs a small numpydoc parser for tooltips. Upstream PR candidate: emit `Field(description=…)`.

### S2: `gs.InteractiveScene`
- Wraps a built `Scene` and exposes `pause/resume/step(n)/reset/rebuild(scene_kwargs, entities_kwargs, sensors_kwargs)`, `supported_features` (`ADD_ENTITY`, `REMOVE_ENTITY`, `SCALE_ENTITY`, `REBUILD`), and recording.
- Commands are **queued and applied in a pre-step callback on the stepping thread**, so any thread can drive it. Studio's server can call it from the asyncio thread.
- `rebuild()` reconstructs the **same `Scene` object in place**. It reuses already-resolved entity descriptions when the spec is unchanged, so assets are not re-parsed.
- **Editing is disabled in `performance_mode=True`** (rebuilds would force kernel recompiles). Studio edits in normal mode, and "Play (performance)" can be a separate fresh build.
- Entities have a pydantic spec (`entity.spec`, `get_entity_spec`). That maps directly onto Studio's `Entity` stage node.

### S3: Build latency (Franka + 10 cubes unless noted)

| Backend | Scenario | Cold build | Warm build | Step |
|---|---|---|---|---|
| CPU | single env | 23.9 s | **2.45 s** | 0.13 ms |
| Metal | single env | 44.2 s | **1.88 s** | 1.7 ms |
| Metal | 1,024 envs | 26.7 s | **1.95 s** | 7.6 ms (≈134k env-steps/s) |
| Metal | Franka + MPM sand (3,375 particles) | 8.0 s* | **2.77 s** | 11.5 ms |
| Metal | 4,096 envs | ❌ `ConstraintState.jac shape (3140, 69, 4096) is too large` | | |

\*after the rigid kernels were already cached.

- The warm-build target (< 3 s) is met on both backends. The cold build (first run per machine and genesis-world version) is 24–44 s. Studio needs a visible compile progress state and a `gs-studio warmup` command that compiles the common kernels after install.
- Large batches can hit allocation limits on Metal. Studio should catch the error and suggest fewer envs.

### S4: Post-build setters (warm runs)
Every setter tested succeeded and the scene kept stepping, with no rebuild:

| Fast (< 10 ms): live while dragging | Slow (70–960 ms): apply on release |
|---|---|
| `set_pos`, `set_quat`, `set_dofs_position`, `set_dofs_kp/kv`, `set_dofs_damping`, `set_dofs_force_range`, `set_friction`, `solver.set_global_sol_params`, cube `set_pos` | `set_dofs_limit` (750–960 ms), `set_dofs_armature`, `set_links_mass`, `set_links_COM`, `set_mass` (70–150 ms) |

Gravity has `set_gravity`/`get_gravity`. Cold first calls of the slow setters take 1.4–1.9 s (kernel compile).

**Plan change:** inspector fields get three badges, not two: live, apply-on-release, and ⟳ rebuild.

### S5: Per-frame transfer
- All link poses to host numpy: **0.006 ms on CPU, ~0.7 ms on Metal** (a fixed sync cost, the same for 22 links or 1,024 × 22).
- Frame size is 28 bytes per link (float32 pos + wxyz quat): 616 B for Franka + cubes, but **630 KB for 1,024 envs**. The default is to stream only the selected env(s), with a "show all envs" toggle when running locally.
- Particles: 12 B each (float32), 6 B each (float16). 3,375 particles = 40 KB per frame in 0.37 ms. At 100k+ particles, use decimation or quantization, or switch to the server-rendered stream.

### S6: Renderers
- macOS / Metal: **rasterizer only**, at 7.9 ms per 640×480 RGB + depth + segmentation frame.
- `gs.renderers.RayTracer` (Luisa): `Failed to import LuisaRenderer`. pip doesn't install it.
- `gs.renderers.BatchRenderer` (Madrona): "only supported on Linux x86-64".
- Nyx (`gs-nyx` 0.1.10): wheels exist for `manylinux x86_64` and `win_amd64` only. Not exposed under `gs.renderers` without the plugin.
- **Plan change:** the photoreal Render viewport and batched rendering for SDG are Linux (and Windows, for Nyx) features. The Mac story is the editor plus rasterized sensors.

### S7: `.gscene`
- A zip of `scene.json` plus `arrays.npz`, with meshes baked in (4.5 MB for a Franka scene). It loads without the original asset files, and entity names round-trip.
- Only rigid and kinematic entities. Cameras and sensors are dropped with a warning. Emitters and force fields raise an error.
- Good for "export / share / attach to a bug report", not suitable as the project format.

### S8: Attach-mode hooks (source reading only)
- `Scene.register_pre_step_callback(cb)` runs on the stepping thread, and returning True vetoes the step. `InteractiveScene` is built entirely on it.
- Attach mode design: a Studio server thread queues commands, and the pre-step callback applies them and publishes the previous step's poses. **There is no post-step hook**, so state is read at the start of the next step (one frame of latency, acceptable). Upstream PR candidate: `register_post_step_callback`.

### S9: `gs` CLI
`genesis/_main.py` builds argparse subparsers by hand (`launch`, `view`, `play`, `replay`, `animate`). There are no entry-point plugins. Studio ships its own `gs-studio` console script. Upstream PR candidate: discover `gs` subcommands via an entry-point group so `gs studio` works.

### Prototype: `spikes/proto/`
`server.py` (aiohttp + Genesis) and `index.html` (three.js 0.170, no build step). Run it with the `p0-proto` config in `.claude/launch.json`, or with `.venv/bin/python spikes/proto/server.py`.

What was verified in the browser:
- Scene geometry (18 links, merged per link in link-local coordinates; reconstruction error vs. `get_vverts()` is 6.5e-8) arrives once as 6.25 MB of raw float32/uint32.
- Pose frames stream at **50 Hz, 512 B/frame, ~205 kbit/s**, paused or playing.
- Joint sliders send commands that echo the equivalent Python (`franka.control_dofs_position([...])`). Setting joint1 to 1.2 rad moved the hand from (0.449, 0) to (0.163, 0.418), the expected rotation.
- Play/Pause/Step/Reset work. Clicking a link in the viewport selects it in the stage tree.

What it showed needs work:
- Geometry payload: 6.25 MB raw for one Franka. Use glTF with meshopt/Draco compression and dedupe repeated meshes before going remote.
- The sim loop runs in the asyncio thread. That's fine for one client and CPU, but the real server should run stepping on its own thread with `InteractiveScene`-style queued commands.

## Upstream PR candidates for genesis-world
1. `Field(description=…)` on option fields (or generate them from the numpydoc docstrings).
2. `Scene.register_post_step_callback`.
3. Entry-point discovery for `gs` subcommands.
4. A friendlier error, or an automatic chunking hint, when batched constraint buffers exceed device limits.
5. macOS wheels for Nyx (ask whether this is planned).

## Not yet covered
- CUDA / Linux numbers (build latency, 4,096-env limits, Nyx/Luisa/Madrona). Needs a Linux GPU box.
- An attach-mode prototype (S8 is from reading the source).
- Large-particle-count streaming (≥100k particles).
