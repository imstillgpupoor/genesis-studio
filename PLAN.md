# Genesis Studio: Plan

**The open-source studio and scene editor for [Genesis World](https://github.com/Genesis-Embodied-AI/genesis-world), and a starting point for teams building their own alternative to NVIDIA Isaac Sim.**

Licensed Apache-2.0, the same as genesis-world. Status: Phase 0 done on macOS/Metal (see [docs/phase0-findings.md](docs/phase0-findings.md)); CUDA/Linux spikes pending. Targets genesis-world v1.5.x. Isaac Sim 6.2 is the parity reference.

---

## 1. Positioning

### What we are
Genesis World has a fast, differentiable, multiphysics engine with a Python API, but no studio. Isaac Sim has a studio, but it is tied to Omniverse, RTX GPUs, and NVIDIA's stack. Genesis Studio fills that gap:

- **An entrypoint.** The first thing a team opens to get into simulation: `pip install genesis-studio`, run `gs-studio`, import a robot, press Play. No script needed to start, and a script is available at every step.
- **A foundation.** Core is a small editor (stage, inspector, viewport, play/stop, command bus) plus a stable extension SDK. Everything else, including robotics tools, sensors, synthetic data, learning, and ROS 2, is built as extensions on that SDK.
- **A starting point, not a finished product.** A team can fork it, or better, ship a **Studio distribution**: core plus their own extensions, branding, and default layout (the way Omniverse Kit apps or VS Code distributions work). The Isaac Sim parity matrix (§5) is a public roadmap that teams and the community build out together.

### Who it's for
1. **Robotics teams and startups** who want an Isaac Sim-style workflow without Omniverse, RTX-only hardware, or a closed stack.
2. **Research labs** already on Genesis who want a GUI for scene setup, debugging, tuning, and demos, without giving up their scripts.
3. **Platform teams** building internal simulation tools who need a permissively licensed base to extend.

### What we are not
- Not a fork of Genesis World. Studio uses only public APIs and sends missing hooks upstream as PRs.
- Not trying to reach full parity alone. The core team owns the core and the reference extensions. The rest of the parity tracks are designed so outside contributors can own them.
- Not competing with the Genesis World maintainers. If upstream wants to adopt Studio, or any part of it, that counts as a win.

---

## 2. Landscape (as of 2026-11-27)

**Nothing equivalent exists in the Genesis ecosystem.** These are the closest things:

| What exists | What it does | What it lacks |
|---|---|---|
| Built-in viewer (`show_viewer=True`, pyrender rasterizer) | Camera control, follow-entity, recording, debug draw API, collision/SDF debug views, keybinds, viewer plugins | Scene tree, inspector, select-by-click, gizmos, undo, save |
| ImGui overlay (`ViewerOptions(enable_gui=True)`) | Play/pause/step/reset, flat entity browser, per-DOF joint sliders, visibility toggles, camera sliders, "Rebuild Scene", custom panels | Hierarchy, property editing, transform gizmos, asset browser, authoring workflow |
| `gs.InteractiveScene` | Enables add/remove entity in the overlay | Barely documented. A natural upstream hook for Studio's live editing |
| `gs` CLI: `launch`, `play`, `replay` (`.gstraj`), `animate` | Opens URDF/MJCF/USD/mesh/`.gscene`, bit-exact trajectory replay | Viewer only |
| `real-time-monitor` (Genesis-Embodied-AI) | Real-time behavior profiler | A developer tool, not an editor |

**Isaac Sim (the reference)** is at 6.2 GA (Oct 2026, Kit 110.4). It runs PhysX and Newton/MuJoCo-Warp backends and ships an MCP server and agent skills, Gaussian splats (NuRec), Isaac Teleop, System Identification, a multi-backend Gain Tuner, ros2_control, and a SimReady library of about 1.5k assets.

---

## 3. Design principles (the "Genesis design language")

Genesis's stated philosophy is: *transparent and Pythonic, one scene / one state, fast at full accuracy, differentiable by design, perception built in, easy to start / easy to scale.* Studio carries these into the editor and adds two of its own:

1. **Every click is a line of Python.** Every edit is a command that prints itself as `gs` code. The console shows the code live. Export to a readable script at any time. No opaque project binary.
2. **One pip install.** `pip install genesis-studio`, then `gs-studio`. No launcher, Nucleus, or Kit. The prebuilt web UI ships inside the wheel.
3. **Thin over Genesis.** Only public Genesis APIs, all behind one adapter module. Missing hooks go upstream.
4. **Attach to your script, don't replace it.** One line, `genesis_studio.attach(scene)`, puts the studio on a live training script.
5. **Remote-first.** The UI is a browser client, so the GPU box can be anywhere. Desktop (Tauri), Jupyter, and WebXR all reuse the same client.
6. **One scene, one state.** A project is a declarative description of a `gs.Scene`. Play builds it. Stop returns to the document.
7. **Batched and differentiable are first-class.** N-env views, heterogeneous envs, and gradient tools.
8. **Extensions over core (new).** If a feature can be an extension, it is one. First-party features use the same public SDK that outside teams get.
9. **Forkable by design (new).** Branding, default layout, bundled extensions, and menus are configuration. A team can ship its own sim product without patching core.

---

## 4. Architecture

```
┌──────────────────── Browser / Tauri / Jupyter / WebXR ────────────────────┐
│ React shell (dockable) │ Viewport (three.js WebGPU) │ Inspector │ Tree │ … │
│ Extension panels (ES modules via web SDK) │ Gizmos, picking, debug draw    │
└────────────▲─────────────── WebSocket (msgpack + binary) / WebRTC ────────┘
             │
┌────────────┴────────────── studio-server (Python, in-process with Genesis) ─┐
│ Transport: Starlette, WS RPC, binary state frames, aiortc video             │
│ Command bus: do / undo / to_python / requires_rebuild ◄─ UI, MCP, scripts   │
│ Stage (document) │ Session: Edit ⇄ Build ⇄ Play/Pause/Step ⇄ Stop          │
│ Extension host + Distribution config (branding, layout, bundled exts)      │
│ gsapi/: the ONLY module that touches genesis-world                         │
└─────────────────────────────────────────────────────────────────────────────┘
             │ in-process
      genesis-world (solvers · Nyx/Luisa/pyrender/Madrona · Quadrants)
```

### 4.1 Stage (document model)
- A tree of typed nodes: `SceneSettings`, `Entity` (morph + material + surface + vis), `Sensor`, `Camera`, `Light`, `Behavior` (Python component), `Group`, `Randomizer`.
- Node fields are typed by Genesis's own option classes, so the inspector is generated from their schemas and new upstream options appear automatically. **Confirmed in P0:** the classes are pydantic models, and 220 of 225 generate JSON schemas. Field docs come from parsing numpydoc docstrings. Five classes (Hybrid, Terrain, Image/DynamicTexture) need hand-written widgets.
- On disk: a `my_project.gstudio/` directory containing `stage.json` (diffable), `assets/`, `behaviors/*.py`, and `recordings/*.gstraj`.
- Interop: `.gscene`, USD, URDF, MJCF, and export to Python.

### 4.2 Command bus
A single abstraction behind undo/redo, the console log, macros, MCP tools, scripting, and later collaboration. Extensions register their own commands, which get all of these for free.

### 4.3 Session lifecycle
- **Built on `gs.InteractiveScene`** (P0 S2). Studio does not invent its own runtime controller. `InteractiveScene` already queues pause/step/reset/rebuild from any thread, applies them on the stepping thread, and rebuilds the same `Scene` object in place, reusing resolved descriptions. The simulation steps on its own thread. The server's asyncio thread only queues commands.
- **Edit:** mutate the document only.
- **Build:** document → entity specs → `gs.Scene` → `scene.build(n_envs=…)`, using Quadrants fastcache. Editing requires `performance_mode=False`, and "Play (performance)" is a separate fresh build.
- **Play/Pause/Step/Stop:** Stop restores the document.
- **Live edits get three inspector badges** (from P0 S4 timings): **live** (< 10 ms: pose, DOF state, kp/kv, damping, force range, friction, solver params, gravity), **apply-on-release** (70–960 ms: mass, COM, armature, joint limits), and **⟳ rebuild** (morph or asset changes, adding or removing entities).
- **Budget:** live edit < 16 ms. Warm rebuild < 3 s (measured 1.9–2.8 s). The cold first compile (measured 24–44 s) gets a visible progress state, plus a `gs-studio warmup` command run after install.

### 4.4 Rendering: two paths
1. **Interactive viewport (client-rendered).** Validated by the P0 prototype: 50 Hz at 512 B/frame (~205 kbit/s) for a Franka + 6 cubes. Per-link meshes in link-local coordinates are uploaded once as compressed glTF (meshopt/Draco, deduped; raw was 6.25 MB for one Franka). After that, each frame carries packed `float32` link poses (28 B/link) plus decimated particle buffers. Batched scenes stream **only the selected env(s)** by default (all 1,024 envs = 630 KB/frame). Gizmos, selection, and debug draw run client-side, so it stays snappy over SSH.
2. **Render and sensor views (server-rendered).** Nyx, Luisa, pyrender, or Madrona frames are sent as H.264 over WebRTC (JPEG over WS as a fallback). Used for photoreal preview, camera sensors, AOVs, and Gaussian splats. **Platform note (P0 S6):** on macOS only the rasterizer is available. Nyx ships Linux x86-64 and Windows wheels, Madrona is Linux x86-64 only, and Luisa isn't pip-installed. Photoreal and batched rendering are Linux/Windows features.

### 4.5 Extension SDK (the product surface for teams)
- **Python side:** entry-point group `genesis_studio.extensions`. Extensions contribute commands, services, stage node types, inspector widgets, importers/exporters, sensors, randomizers, writers, menu items, and MCP tools.
- **Web side:** `@genesis-studio/sdk` npm package. Panels are ES modules loaded at runtime, with typed access to stage state, selection, commands, and plots.
- **Stability tiers:** `stable` (semver-guarded, deprecation window ≥ 2 minor releases), `provisional`, and `internal`. Downstream teams build on `stable` only.
- **Tooling:** `gs-studio new-extension`, hot reload, an extension test harness (headless session + golden stages).

### 4.6 Studio distributions
`gs-studio new-distribution acme-sim` scaffolds a pip package that pins a core version and declares app name, icon, theme, default layout, bundled extensions, default project template, and menu overrides. The result runs as `acme-sim`. This is the main path for "start here and build your own Isaac Sim alternative."

### 4.7 Attach mode
`genesis_studio.attach(scene)` hooks a running script through `Scene.register_pre_step_callback`, the same mechanism `InteractiveScene` uses, with no native viewer needed. The script owns stepping. The callback applies queued Studio commands and publishes poses, and Studio is read-mostly with live setters. Genesis has no post-step hook, so state is read at the next pre-step (one frame of latency). "Detach to project" snapshots the scene into a `.gstudio` document.

### 4.8 Agent surface
An MCP server exposes the command bus plus queries (stage, state, render a view, run N steps, read sensor). Claude Code skills cover common workflows. Isaac Sim shipped this in 6.1–6.2, so it is table stakes.

### 4.9 Stack

| Layer | Choice | Why |
|---|---|---|
| Server | Python ≥3.12, Starlette, `websockets`, msgpack, `aiortc` | Same process and Python range as genesis-world |
| Client | TypeScript, React, three.js (WebGPU with WebGL2 fallback), dockview, React Flow, uPlot, Monaco | Mature, permissively licensed (MIT/Apache) |
| Desktop | Tauri (later) | Thin native wrapper |
| Notebook | anywidget | Viewport and inspector in Jupyter |
| Docs | MkDocs Material + mkdocstrings | Same Python-docs feel as the ecosystem |

Alternative considered: extending the native ImGui overlay. It is simpler, but gives up remote use, Jupyter, WebXR, and a web extension SDK that teams can build product UI with. Studio may still upstream small overlay fixes.

---

## 5. Parity matrix: Isaac Sim 6.2 → Genesis Studio

**Owner:** **Core** = core team, in the core package. **Ref** = core team, as a reference extension. **Open** = an extension track designed for community or partner ownership, with a spec and scaffold from the core team.

| Isaac Sim area | Isaac feature | Genesis Studio equivalent | Genesis building blocks | Phase | Owner |
|---|---|---|---|---|---|
| **Editor shell** | Viewport, Stage tree, Property panel, layouts, prefs, shortcuts | Dockable shell, multi-viewport, hierarchical stage tree, schema-driven inspector, layouts, prefs, shortcut map | Stage + option schemas | P1 | Core |
| | Selection modes, gizmos, snapping, measure | Entity/link/geom selection, translate/rotate/scale gizmos (local/world, snap), measure | Client raycast, `set_pos/quat` | P1 | Core |
| | Undo/redo, copy/paste, grouping | Command bus | — | P1 | Core |
| | Script Editor, Python server, Jupyter, VS Code | Console with live `gs` log, Monaco editor, Jupyter widget, attach mode | `to_python` | P1 | Core |
| | Content / Material / Asset browsers | Asset browser (bundled Genesis assets, local folders, HF Hub), material browser | `gs` assets | P1 / P8 | Core / Open |
| **Sim control** | Play/Pause/Stop, timeline, stepping settings | Play/Pause/Step/Stop, realtime factor, dt/substeps, timeline scrubbing over recordings | `scene.step`, `.gstraj` | P1 | Core |
| | Simulation Data Visualizer, Physics Inspector, Debug window | Live plots, physics inspector (contacts, forces), perf HUD | Debug draw, real-time-monitor | P2 | Ref |
| **Import / export** | URDF/MJCF/USD importers, URDF exporter, Onshape/CAD, ShapeNet, Heightmap | Import wizard (URDF/MJCF/USD/OBJ/GLB/3DGS) with fixed base, convexify, decimate, merge links; exporters to URDF/MJCF/USD/`.gscene`/Python; heightfield terrain; CAD via STEP→mesh | `gs.morphs.*`, USD parser | P1 / P2 / P8 | Core / Open (CAD) |
| | Asset Transformer, Asset Validation, SimReady tiers | **Genesis-Ready validator**: inertia, mass, collision coverage, joint limits, self-collision, solver compatibility | — | P2 | Ref |
| **Robot setup** | Robot Assembler | Attach a gripper or tool to a flange, merge into one articulation | Morph composition | P2 | Ref |
| | Robot & Joint Inspector, Robot Poser / IK | Joint tree, limits, drives; drag the end-effector → IK; named poses | `inverse_kinematics` | P2 | Ref |
| | Gain Tuner | Per-DOF kp/kv, step/sinusoid/chirp tests, tracking plots, auto-tune | `set_dofs_kp/kv` | P2 | Ref |
| | System Identification | **Gradient-based SysID** fitted to real logs, tuned vs. untuned validation | Differentiable rigid sim | P6 | Ref |
| | Self-Collision Detector, Mesh merge, Grasp Editor, Surface Gripper, XRDF | Self-collision pair editor, collision-mesh editor (convex decomposition), grasp editor, suction gripper behavior | Collision geoms, coacd | P2 | Open |
| | Virtual Gantry | Kinematic gantry/mocap behavior | Kinematic entities | P2 | Open |
| **Physics** | PhysX + Newton backends, MuJoCo attribute editor | Per-solver panels: Rigid, MPM, SPH/DFSPH, PBD, FEM, coupler (explicit / SAP / IPC); hybrid entities | `gs.options.*Options` | P1 (rigid) / P3 | Core / Ref |
| | Deformables, hydroelastic contacts | **Full multiphysics authoring**: MPM, FEM, PBD, and SPH materials; emitters; particle viz | `gs.materials.*` | P3 | Ref |
| **Sensors** | Camera, depth, RTX lidar/radar, IMU, contact, effort, joint state, raycast | Sensor authoring, viz, plots, noise: camera, depth, lidar, IMU, contact, tactile, temperature, surface distance | Genesis sensors | P4 | Ref |
| | Camera calibration API | Intrinsics/extrinsics editor, FOV coverage overlay | Camera sensors | P4 | Open |
| **Rendering** | RTX raster/path tracing, materials, lights, HDRI | Raster / Nyx / Luisa modes; material, light, and HDRI editors; AOV picker | Nyx, Luisa, pyrender | P4 | Ref |
| | NuRec Gaussian splats | 3DGS import, render, collision proxy | Nyx 3DGS | P4 | Open |
| **Synthetic data** | Replicator, Synthetic Data Recorder | SDG panel + `genesis_studio.synth` API: randomizers, annotators, writers (COCO, KITTI, BOP, HDF5, Zarr, **LeRobot**), batch rendering across thousands of envs | Madrona, `n_envs` | P5 | Ref (API) / Open (writers) |
| | MobilityGen, Grasping/Teleop/Cosmos SDG, Infinigen | Nav-trajectory gen, grasp dataset gen, teleop→dataset, video-model augmentation hook, procedural environments | — | P5 / P8 | Open |
| | Replicator Agent, behavior trees, VLM captioning | Scripted actors via Behaviors + py_trees, VLM captioning writer | — | P5 | Open |
| **Visual scripting** | OmniGraph / Action Graph | Behaviors first (Python components). A node graph later that **compiles to readable Python** | Command bus, React Flow | P2 / P8 | Core / Ref |
| **Motion gen** | Motion Generation API, cuMotion, PINK, wheeled controllers | Planner panel (`plan_path`/OMPL), batched IK, optional cuRobo, autodiff trajectory optimization, wheeled-base controllers | IK, planning, autodiff | P2 / P6 | Ref / Open (cuRobo) |
| | State machines / behavior trees | py_trees behavior + BT viewer | — | P6 | Open |
| **Learning** | Isaac Lab envs, policy deploy, ONNX, SIL tests | Train tab: env builder from the stage, launch rsl_rl / skrl / Eden, live curves, policy playback, ONNX export, `.gstraj` regression tests | Parallel envs, `gs replay` | P6 | Ref |
| **Teleop** | Isaac Teleop | Keyboard/gamepad/SpaceMouse, **WebXR** (no CloudXR), LeRobot leader arms (SO-100/101), retargeting, record to LeRobot | IK | P6 | Ref / Open (devices) |
| **ROS / external** | ROS 2 bridge, Nav2, MoveIt 2, ros2_control, ZeroMQ | ROS 2 extension (clock, TF, joint_states, sensors, cmd_vel, namespaces), ros2_control interface, MoveIt 2 / Nav2 samples, ZeroMQ | rclpy | P7 | Open (spec'd by core) |
| **Assets** | SimReady library, asset browser, asset search | Curated library run through the validator, semantic search, tags | — | P8 | Open |
| **Cloud** | WebRTC livestream, Docker, cloud guides | Browser by default, Docker image, one-command cloud launch (SkyPilot) | — | P1 / P8 | Core / Open |
| **Extensions** | Kit extensions, templates, hot reload | Extension SDK, templates, hot reload, **distributions**, registry | — | P1 / P8 | Core |
| **AI / agents** | MCP server, agent skills | MCP over the command bus, Claude Code skills, text-to-scene | Command bus | P1 / P8 | Core / Open |

---

## 6. Beyond parity (what to lead with in marketing)

1. **Multiphysics authoring:** soft bodies, granular media, fluids, and cloth coupled with robots.
2. **Differentiable tooling:** gradient SysID, trajectory optimization, "optimize this field" from the inspector.
3. **Batched-env view:** inspect and edit N heterogeneous envs, preview randomization before training.
4. **Bit-exact replay timeline:** scrub, compare runs, fork from any frame.
5. **Attach mode:** keep your script and gain a studio.
6. **Lightweight and open:** pip, browser, laptop-to-datacenter, macOS (Metal), Apache-2.0, distributions for your own branded sim.

---

## 7. Roadmap

P1 is the public launch. After P2, the remaining phases are parallel tracks: the core team ships the reference extension and spec for each, and Open items are labeled for contributors.

| Phase | Deliverable | Exit criteria |
|---|---|---|
| **P0: Spikes** ✅ macOS / ⏳ CUDA | Answers to §10, plus a throwaway WS → three.js Franka pose stream | Architecture confirmed on macOS/Metal. CUDA/Linux numbers still to collect |
| **P1: Editor core + SDK, v0.1 (public launch)** 🚧 M1 done | Shell, viewport, tree, inspector, gizmos, undo, play/stop, URDF/MJCF/USD/mesh import, `.gstudio` save/load, export to Python, console, attach mode, MCP, extension SDK (`stable` subset), `new-extension` / `new-distribution` templates, docs site, 3 sample projects | A new user goes from `pip install` to a playing robot in < 5 min. A team ships a branded distribution with one custom panel in < 1 day using only the docs |
| **P2: Robotics, v0.2** | Robot/joint inspector, IK poser, gain tuner, assembler, validator, plots, physics inspector, behaviors, recording + timeline | Tune a new arm and record and replay a pick-and-place with no code |
| **P3: Multiphysics, v0.3** | Solver and material panels, emitters, coupling, particle LOD | A robot-pours-liquid scene authored entirely in the UI |
| **P4: Sensors & rendering, v0.4** | Sensor authoring/viz, calibration, Nyx/Luisa viewport, AOVs, 3DGS | Sensor rig with live plots, plus a photoreal render of the same view |
| **P5: Data, v0.5** | SDG API + panel, randomizers, annotators, writers incl. LeRobot | 100k labeled frames from a randomized scene in one job |
| **P6: Learning & teleop, v0.6** | Train tab, policy playback, ONNX, gradient SysID, trajectory optimization, WebXR + leader-arm teleop | Teleop → dataset → train → playback inside Studio |
| **P7: Integrations, v0.7** | ROS 2, ros2_control, MoveIt 2 / Nav2, ZeroMQ | MoveIt 2 plans against a Studio-simulated arm |
| **P8: Ecosystem, v1.0** | Extension registry, asset library + search, node graph, procedural environments, Docker/cloud, Tauri, collaboration | Third-party extensions and at least one external distribution exist. Parity table all ✅ |

### P1 progress

**Milestone 1, the editor core (done 2026-11-27).** It is tested end to end in a browser on macOS/CPU.
- `core/`: stage document (stores only explicitly-set option params), option registry (pydantic JSON schemas + numpydoc field docs), undoable command bus where each command prints its Genesis Python, `.gstudio` save/load, export to a standalone script.
- `gsapi/`: a runtime thread that owns Genesis. Live edits use setters (no rebuild). Structural edits rebuild in place through `gs.InteractiveScene`. Play snapshots state, and Stop restores it and re-applies live edits made during play.
- `server/` + `gs-studio` CLI: WebSocket protocol with an ordered per-client queue, droppable pose frames, and strict browser-safe JSON.
- `web/`: React + three.js. Stage tree, schema-driven inspector with live/⟳ badges, viewport picking, move/rotate gizmo (drag previews, release commits), asset browser, console, transport, undo/redo, shortcuts.
- 23 tests (core, runtime, WebSocket end to end), plus 1 example project.

Lessons that changed the code:
- `InteractiveScene.rebuild` reuses *resolved* scene options, so sizes Genesis auto-derived for the old scene stick. A ground-only first build left `max_contacts=0`. Studio now always passes fresh options (an upstream issue to file).
- Genesis option schemas contain `inf` defaults. Python's `json` writes `Infinity`, which browsers reject, so the wire encoder is strict.

**Remaining for v0.1:**
- ✅ **M2 (done 2026-11-27):** attach mode (`genesis_studio.attach(scene)`: an `AttachedRuntime` does its Genesis work inside the script's `scene.step()` through a pre-step callback, vetoes steps to pause, refuses structural edits, and snapshots minimal option params), MCP server (`gs-studio mcp`, 20 tools over the studio WebSocket, verified over stdio with the MCP client SDK), USD stages (`scene.add_stage`, mapped back to stage nodes by USD file), project-relative assets, and a Claude Code skill.
- ✅ **M3 (done 2026-11-27):** extension SDK 1.0 (`genesis_studio.sdk`: `Extension`, `ExtensionContext` with ops, commands, panels, actions, events, `execute`, provisional `with_scene`; `Macro` command; web panel API in `sdk/web-api.d.ts`), entry-point discovery, `Distribution` branding (`run(DISTRIBUTION)`), `new-extension` / `new-distribution` templates, `ExtensionHarness` for testing, two reference extensions, and MCP tools for extensions. Verified by installing a generated extension plus distribution and running both in the browser.
- ✅ **M4 (done 2026-11-27):** dockable, persisted layout (dockview 8.9) with extension panels docked by location; geometry deduplicated and quantized to uint16 (Franka scene 6.25 MB → 3.19 MB raw → 1.24 MB gzip over HTTP, ≤2.3 µm error on robot links); import dialog generated from each morph's schema; 2 more samples (UR5e tabletop, Go2); MkDocs Material site; CONTRIBUTING (DCO), Code of Conduct, SECURITY, issue/PR templates; packaging metadata and sdist; GitHub Actions CI (web build, ruff, pytest, docs, wheel-content check). A glTF/meshopt encoder was not needed. CI has not run on GitHub yet; its steps were reproduced locally in a clean clone.
- ✅ **M5 (done 2026-11-27): design system "Cyanotype".** Researched Astryx (Meta, MIT; adopted its CSS-variable theming approach, not its React 19 / StyleX components, which target roomy SaaS), the W3C DTCG token format (stable 2025.10), and legibility-engineered type. Tokens in DTCG JSON compiled by Style Dictionary 5.7 into CSS variables and three.js hex, with a WCAG contrast gate that fails the build. Atkinson Hyperlegible Next and Mono (OFL), OKLCH colour, dark Cyanotype and light Vellum themes, custom drafting icon set, transport bay with simulation clock, title-block status bar, drafting-grid viewport with scale bar and redline selection. See docs/design-system.md.
- **Still to check:** CUDA/Linux runs, and multi-client editing (works by design, but untested).

---

## 8. Open-source project setup

| Item | Decision |
|---|---|
| License | **Apache-2.0** (done; matches genesis-world). Add a `NOTICE` file once third-party code is vendored |
| Contributions | DCO sign-off (`git commit -s`), no CLA. Lowest friction for companies |
| Governance | Maintainer-led at first. `GOVERNANCE.md` with a path to a maintainers group once there are regular outside contributors |
| Change process | Lightweight RFCs (`rfcs/`) for anything touching the `stable` SDK or the file format |
| Versioning | SemVer. The `stable` SDK has a deprecation window of ≥ 2 minor releases. A compatibility matrix against genesis-world versions |
| Repo docs | README, CONTRIBUTING, CODE_OF_CONDUCT (Contributor Covenant), SECURITY, issue/PR templates, AGENTS.md / CLAUDE.md (as genesis-world does) |
| CI | GitHub Actions: lint, type-check, unit tests, headless golden-stage tests on CPU backend; GPU tests on a self-hosted runner later; nightly against genesis-world main |
| Releases | Tag-driven PyPI + npm publish; changelog via release notes |
| Community | GitHub Discussions + Discord; `good first issue` / `track:<name>` labels for Open tracks |
| Telemetry | **None by default.** Matches the transparency principle |

---

## 9. Launch and marketing

**Tagline:** *The open-source studio for Genesis World. Start here to build your own Isaac Sim alternative.*

**Messaging pillars**
1. **An entrypoint into simulation.** GUI first, Python always ("every click is a line of Python").
2. **A foundation for your own product.** Extension SDK + distributions, Apache-2.0.
3. **What Isaac Sim can't do.** Multiphysics, differentiable tools, batched envs, runs on a Mac and over SSH.
4. **An honest roadmap.** The public parity matrix shows exactly what's done and what's open to contribute.

**Launch assets (ready by v0.1)**
- 60-second demo video: import robot → play → tune → export Python.
- GIFs for the README. Three sample projects. "Build your own sim distribution in 10 minutes" tutorial.
- A "Genesis Studio vs. Isaac Sim" page generated from the parity matrix, with ✅ / 🚧 / open status. Honest, including where Isaac is ahead.
- Benchmarks only where we've measured them ourselves. Genesis's upstream speed claims are cited as theirs.

**Channels:** genesis-world GitHub Discussions and Discord, X, Show HN, r/robotics, LinkedIn, ROS Discourse (when the ROS 2 track lands), workshop demos at CoRL / ICRA / RSS.

**Success metrics:** GitHub stars, PyPI downloads, extensions published, external distributions, outside contributors per month, Open tracks claimed.

**Trademark hygiene:** Refer to Isaac Sim by name only to describe compatibility or comparison ("an open-source alternative to NVIDIA Isaac Sim"). No NVIDIA logos. A README disclaimer says Genesis Studio is an independent project, not affiliated with or endorsed by NVIDIA or Genesis AI (update this if upstream endorses it).

---

## 10. Phase 0 results

Full details and numbers are in [docs/phase0-findings.md](docs/phase0-findings.md) (genesis-world 1.5.0, Apple M5, CPU and Metal).

| # | Question | Result |
|---|---|---|
| S1 | Option classes introspectable? | ✅ pydantic. 220/225 schemas. Docs come from numpydoc docstrings |
| S2 | `gs.InteractiveScene`? | ✅ A viewer-agnostic edit controller with in-place rebuild. Studio's Session builds on it |
| S3 | Build latency | ⚠️ 1.9–2.8 s warm, 24–44 s cold. 4,096 envs × Franka + 10 cubes exceeds Metal buffer limits; 1,024 is fine |
| S4 | Post-build setters | ✅ Every one tested works. Live (< 10 ms) vs. apply-on-release (70–960 ms) |
| S5 | Pose/particle transfer | ✅ 0.006 ms CPU / 0.7 ms Metal. 28 B/link/frame |
| S6 | Renderers by platform | ⚠️ macOS: rasterizer only. Nyx: Linux x86-64 and Windows. Madrona: Linux x86-64 |
| S7 | `.gscene` as interchange | ⚠️ Rigid/kinematic only, drops sensors and cameras. Export-only; `stage.json` stays the project format |
| S8 | Attach-mode hooks | ✅ `register_pre_step_callback` (from reading the source; not prototyped) |
| S9 | `gs` CLI extensible? | ❌ No. Ship `gs-studio`, and propose entry-point subcommands upstream |
| — | WS → three.js prototype | ✅ 50 Hz, 512 B/frame, picking, sliders echoing Python |

**Still open:** CUDA/Linux numbers (build latency, 4,096-env limits, Nyx/Luisa/Madrona), an attach-mode prototype, and streaming ≥100k particles.

**Upstream PR candidates:** `Field(description=…)` on options, `register_post_step_callback`, entry-point `gs` subcommands, a clearer error for oversized batched buffers, and macOS Nyx wheels (ask first).

---

## 11. Repo layout (proposed)

```
genesis-studio/
  python/genesis_studio/
    core/          # stage, commands, session, schema introspection
    gsapi/         # sole adapter over genesis-world
    server/        # transport, RPC, streaming, WebRTC
    sdk/           # stable Python extension API
    mcp/           # MCP server
    ext/           # reference extensions: robotics/, physics/, sensors/, synth/, learn/, teleop/
    attach.py
  web/             # pnpm workspace
    shell/ viewport/ panels/
    sdk/           # @genesis-studio/sdk (published to npm)
  templates/       # new-extension, new-distribution, new-project
  docs/            # MkDocs site
  rfcs/
  skills/          # Claude Code skills
  examples/        # sample .gstudio projects
  tests/
```

---

## 12. Risks

| Risk | Mitigation |
|---|---|
| **Upstream API churn** (genesis-world releases every 1–3 weeks) | All access goes through `gsapi/`. A pinned compatible range. Nightly CI against main. Golden-stage tests |
| **SDK churn breaks downstream teams** | Stability tiers, RFCs for `stable` changes, deprecation windows, distribution template pins core |
| **Scope**: Isaac Sim has a large team behind it | Core stays small. Parity lives in extension tracks with clear owners. v1.0 is the parity target, not v0.1 |
| **Adoption**: teams try it once and leave | Polished P1 onboarding (< 5 min to a playing robot), sample projects, distribution tutorial, fast issue response |
| **Maintainer bandwidth** | Open tracks with specs and scaffolds. Recruit track owners from early adopter teams. Automate CI and releases |
| **Particle bandwidth** | Server-side decimation/LOD, quantized buffers, fall back to the server-rendered stream |
| **Build latency** hurts the edit/play loop | Build cache, fastcache, maximize live setters |

---

## 13. Immediate next steps

1. ~~Run P0 spikes on macOS/Metal~~ (done). Re-run `spikes/` on a CUDA Linux box to fill in S3/S6 numbers.
2. Start P1: scaffold the §11 layout. Port the prototype into `server/` with stepping on its own thread through `InteractiveScene`, and build the schema-driven inspector from S1.
3. Add repo docs: README (done), CONTRIBUTING with DCO, CODE_OF_CONDUCT, SECURITY, issue templates.
4. Open a GitHub Discussion on genesis-world introducing the project, sharing the P0 findings, and proposing the upstream PRs listed in §10.
5. Create the GitHub repo and publish (when ready).
