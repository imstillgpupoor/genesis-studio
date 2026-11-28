# Genesis Studio: Plan

An editor and workbench for the [Genesis World](https://github.com/Genesis-Embodied-AI/genesis-world) simulator, aiming for feature parity with NVIDIA Isaac Sim and built in Genesis's own design language.

Status: planning, as of 2026-11-27. Targets genesis-world v1.5.x and uses Isaac Sim 6.2 as the parity reference.

---

## 1. Competitive landscape

**There is no studio or scene editor in the Genesis ecosystem today.** These are the closest things:

| What exists | What it does | What it lacks |
|---|---|---|
| Built-in viewer (`show_viewer=True`, pyrender rasterizer) | Camera control, follow-entity, on-screen recording, debug draw API, debug/collision/SDF view modes, keybinds, viewer plugins | No scene tree, inspector, picking-to-select, gizmos, undo, or save |
| ImGui overlay (`ViewerOptions(enable_gui=True)`, `imgui-bundle`) | Play/pause/step/reset, flat entity browser, per-DOF joint sliders, visual/collision/wireframe toggles, camera sliders, "Rebuild Scene", custom panels via `ImGuiOverlayPlugin.register_panel` | No hierarchy, no property editing, no transform gizmos, no asset browser, no authoring workflow |
| `gs.InteractiveScene` | Enables "Add Entity" / remove entity in the overlay | Barely documented. **It shows upstream is moving toward live editing** |
| `gs` CLI: `launch`, `play`, `replay` (`.gstraj`), `animate` | Opens URDF/MJCF/USD/mesh/`.gscene`, bit-exact trajectory replay | Viewer only |
| `real-time-monitor` (Genesis-Embodied-AI) | Real-time behavior profiler (GUI + probe) | A developer tool, not an editor |

The Genesis-Embodied-AI GitHub org, genesis.ai, and community search turn up no studio, web UI, cloud platform, SDG product, or asset library. Genesis AI's only commercial item listed is the "Eno" waitlist.

**Strategic risk:** Genesis AI just announced a $500M Series A, and `gs.InteractiveScene` suggests editing is on their radar. Plan accordingly (see §9).

**Isaac Sim (the reference)** is at 6.2 GA (Oct 2026, Kit 110.4). It is now multi-backend (PhysX + Newton/MuJoCo-Warp), ships an MCP server and agent skills, Gaussian splats (NuRec), Isaac Teleop, System Identification, a multi-backend Gain Tuner, ros2_control, and a SimReady library of about 1.5k assets. Cortex and Lula are removed or deprecated in favor of cuMotion and the new Motion Generation API.

---

## 2. Design principles (the "Genesis design language")

Genesis's stated philosophy is: *transparent and Pythonic, one scene / one state, fast at full accuracy, differentiable by design, perception built in, easy to start / easy to scale (single pip install).* Studio carries these into the editor:

1. **Every click is a line of Python.** Every edit is a command that knows how to print itself as `gs` API code. The console shows that code live. A project can be exported to a plain, readable Python script at any time, with no opaque project binary.
2. **`pip install genesis-studio`, then `gs-studio`.** No launcher, no Nucleus, no Kit. A single wheel ships with the prebuilt web UI.
3. **Thin over Genesis, never a fork.** Studio uses only public Genesis APIs. Anything missing goes upstream as a PR to genesis-world. Studio never patches physics.
4. **Attach to your script, don't replace it.** Researchers keep their training scripts. One line, `genesis_studio.attach(scene)`, gives them the full studio on a live scene. This is the Genesis equivalent of Isaac's "standalone Python vs GUI" split, but unified.
5. **Remote-first.** The UI is a browser client, so the GPU box can be anywhere (SSH tunnel, cluster node, cloud). Desktop, Jupyter, and WebXR fall out of the same client.
6. **One scene, one state.** The project document is a declarative description of a `gs.Scene`. Play builds it. Stop returns to the document.
7. **Batched and differentiable are first-class UI concepts.** Show N environments, edit heterogeneous envs, and visualize and optimize gradients. Isaac can't do this.

---

## 3. Architecture

```
┌──────────────────────── Browser / Tauri / Jupyter / WebXR ───────────────────────┐
│ React shell (dockable layout) │ Viewport (three.js WebGPU) │ Inspector │ Tree │ … │
│ Client state mirror (zustand) │ Gizmos, picking, debug draw (client-side)          │
└──────────────▲──────────────── WebSocket (msgpack + binary) / WebRTC ─────────────┘
               │
┌──────────────┴─────────────────── studio-server (Python, same process as Genesis) ─┐
│ Transport: Starlette/FastAPI, WS RPC, binary state frames, aiortc video          │
│ Command bus: do / undo / to_python / validate  ◄── UI, MCP, scripts, collab       │
│ Stage (document): settings, entities, sensors, cameras, lights, behaviors        │
│ Session: Edit ⇄ Build ⇄ Play/Pause/Step ⇄ Stop, with live setters while playing   │
│ Services: importers, assets, sensors, SDG, learning, ROS 2, teleop, recorder      │
│ Extension host: entry-point plugins (Python + optional web bundle)                │
│ Genesis adapter (gsapi/): the ONLY module importing genesis internals             │
└───────────────────────────────────────────────────────────────────────────────────┘
               │ in-process
        genesis-world (solvers · Nyx/Luisa/pyrender/Madrona · Quadrants)
```

### 3.1 Stage (document model)
- A tree of typed nodes: `SceneSettings` (sim/rigid/MPM/SPH/PBD/FEM/coupler/vis options), `Entity` (morph + material + surface + vis options), `Sensor`, `Camera`, `Light`, `Behavior` (Python component), `Group`, and `Randomizer`.
- **Node fields are typed by Genesis's own option classes.** The inspector is generated from their schemas, so new upstream options show up automatically (assumption to verify in Phase 0, item S1).
- On disk: a `my_project.gstudio/` directory containing `stage.json` (diffable, merge-friendly), `assets/`, `behaviors/*.py`, and `recordings/*.gstraj`.
- Interop: import and export `.gscene` (`scene.export`), USD, URDF, and MJCF. Export to Python script.

### 3.2 Command bus
A single abstraction powers undo/redo, macro recording, the Python console log, MCP tools, scripting, and (later) multi-user collaboration. Commands are small dataclasses with `do`, `undo`, `to_python`, and `requires_rebuild`.

### 3.3 Session lifecycle
- **Edit:** mutate the document only. Nothing is compiled.
- **Build:** document → `gs.Scene` → `scene.build(n_envs=…)`, using Quadrants fastcache. Show progress, and cache the build keyed by document hash.
- **Play/Pause/Step/Stop:** Stop restores the document state.
- **Live edits during Play:** fields with runtime setters (poses, DOF targets, gains, and others; S4) apply immediately. Fields that need a rebuild get a ⟳ badge in the inspector and are queued.
- **Latency budget:** transform edit while playing < 16 ms; full rebuild of a Franka + 10 objects scene < 3 s warm.

### 3.4 Rendering: two paths
1. **Interactive viewport (client-rendered).** Meshes are uploaded once as glTF. Each frame streams packed `float32` link poses plus particle buffers with LOD and decimation. Selection, gizmos, grids, and debug draw are all client-side. This uses little bandwidth, feels snappy over SSH, and needs no server GPU rendering.
2. **Render viewport and sensor views (server-rendered).** Nyx, Luisa, pyrender, or Madrona camera output is encoded to H.264 over WebRTC (JPEG over WS as a fallback). Used for photoreal preview, camera sensors, AOVs (depth, segmentation, normals), and Gaussian splats.

Picking: client raycast → `(entity, link, geom)` IDs → server.

### 3.5 Extensions
- A Python entry-point group `genesis_studio.extensions`. An extension can provide commands, services, menu items, panels (a web ES-module bundle), node types, importers, writers, and randomizers.
- **First-party features are built as extensions** (as Isaac does), which forces the API to stay good.
- Hot reload in dev mode. A registry (index on GitHub) comes later.

### 3.6 Attach mode
`genesis_studio.attach(scene, port=…)` hooks a user's running script (via the viewer-plugin / step-hook API; S8). In attach mode the user's script owns stepping and Studio is read-mostly with live setters. "Detach to project" snapshots the live scene into a `.gstudio` document.

### 3.7 Agent surface
An MCP server exposes the command bus plus query APIs (stage, state, render a view, run N steps, read sensor). Claude Code skills cover common workflows (import robot, tune gains, build SDG job). This comes almost for free because of §3.2. Isaac shipped this in 6.1–6.2, so it is table stakes now.

### 3.8 Stack

| Layer | Choice | Why |
|---|---|---|
| Server | Python ≥3.12, Starlette/FastAPI, `websockets`, msgpack, `aiortc` | Same process and Python range as genesis-world |
| Client | TypeScript, React, three.js (WebGPU with WebGL2 fallback), dockview, React Flow, uPlot, Monaco | Mature, permissively licensed, handles big trees and tables, plus node graph, plots, and a code editor |
| Desktop | Tauri shell (later) | Small native wrapper around the same client |
| Notebook | anywidget | Embed the viewport and inspector in Jupyter |
| Packaging | One wheel, prebuilt web assets inside | Keeps "single pip install" true |

**Alternative considered: extend the native ImGui overlay** (imgui-bundle already includes docking, ImGuizmo, node-editor, and implot, and Genesis depends on it). That route stays all-Python and has zero web stack, but it gives up remote and headless use, WebXR, Jupyter, collaboration, and rich tables and text editing. Studio may still upstream small overlay fixes, but this is not the main product.

---

## 4. Parity matrix: Isaac Sim 6.2 → Genesis Studio

Phases: P1 Editor core · P2 Robotics · P3 Multiphysics · P4 Sensors & rendering · P5 Data · P6 Learning & teleop · P7 Integrations · P8 Ecosystem.

| Isaac Sim area | Isaac feature | Genesis Studio equivalent | Genesis building blocks | Phase |
|---|---|---|---|---|
| **Editor shell** | Viewport, Stage tree, Property panel, layouts, preferences, shortcuts | Dockable shell, multi-viewport, hierarchical Stage tree, schema-driven Inspector, layout presets, prefs, shortcut map | Stage + option schemas | P1 |
| | Selection modes, transform gizmos, snapping, measure | Entity/link/geom selection, translate/rotate/scale gizmos (local/world, snap), measure tool | Client raycast, `set_pos/quat` | P1 |
| | Undo/redo, copy/paste, grouping | Command bus | — | P1 |
| | Script Editor, Python server, Jupyter, VS Code | Console with live `gs` code log, Monaco script editor, Jupyter widget, attach mode | Command `to_python` | P1 |
| | Content / Material / Asset browsers | Asset browser (Genesis bundled assets, local folders, HF Hub), material browser | `gs` assets dir | P1 / P8 |
| **Simulation control** | Play/Pause/Stop, timeline, physics stepping settings | Play/Pause/Step/Stop, realtime factor, dt/substeps; timeline scrubbing over recordings | `scene.step`, `realtime_factor`, `.gstraj` | P1 |
| | Simulation Data Visualizer, Physics Inspector, Debug window | Live plot panel (any state or sensor signal), physics inspector (contacts, forces, constraint stats), perf HUD (steps/s, compile time) | Debug draw, `RigidVisOptions.contact_force_scale`, real-time-monitor | P2 |
| **Import / export** | URDF importer/exporter, MJCF importer, USD, Onshape/CAD Converter, ShapeNet, Heightmap | Import wizard (URDF/MJCF/USD/OBJ/GLB/3DGS) with options (fixed base, convexify, decimate, merge fixed links); exporters to URDF/MJCF/USD/`.gscene`/Python; heightfield terrain generator; CAD via STEP→mesh (OCP) | `gs.morphs.*`, USD parser, terrain morph | P1 / P2 / P8 |
| | Asset Transformer, Asset Validation, SimReady tiers | **"Genesis-Ready" validator**: inertia sanity, mass, collision coverage, joint limits, self-collision, solver compatibility (rigid/MPM/FEM) | — | P2 |
| **Robot setup** | Robot Assembler | Attach gripper or tool to arm flange, merge into one articulation | Morph composition | P2 |
| | Robot & Joint Inspector, Robot Poser / IK | Joint tree, limits, drives; drag end-effector → IK pose; save named poses | `inverse_kinematics`, batched IK | P2 |
| | Gain Tuner (step/sinusoid/stress, multi-backend) | Gain Tuner: kp/kv per DOF, step/sinusoid/chirp tests, tracking-error plots, auto-tune | `set_dofs_kp/kv`, PD control | P2 |
| | System Identification (experimental) | **Gradient-based SysID**: fit mass, friction, damping, and gains to real logs via autodiff, with tuned/untuned validation | Differentiable rigid sim | P6 |
| | Self-Collision Detector, Mesh merge, Grasp Editor, Surface Gripper, XRDF editor | Self-collision pair editor, collision mesh editor (convex decomposition params), grasp editor (pose library), suction gripper behavior | Collision geoms, coacd | P2 |
| | Virtual Gantry | Kinematic gantry/mocap body behavior | Kinematic entities | P2 |
| **Physics** | PhysX + Newton backends, MuJoCo attribute editor | Per-solver settings panels: Rigid, MPM, SPH/DFSPH, PBD, FEM, and coupler (explicit / SAP / IPC); hybrid entities | `gs.options.*Options` | P1 (rigid) / P3 |
| | Deformables (limited), hydroelastic contacts | **Full multiphysics authoring**: MPM materials (elastic, plastic, sand, snow, liquid), FEM (elastic, muscle), PBD (cloth, elastoplastic, liquid), SPH liquids, emitters, particle viz modes | `gs.materials.*`, emitters | P3 |
| **Sensors** | Camera, depth, RTX lidar/radar/acoustic, IMU, contact, effort, joint state, raycast | Sensor authoring + viz (frustums, rays, contact arrows) + live plots + noise models: camera, depth, lidar, IMU, contact force, tactile, temperature grid, surface distance | Genesis sensors API | P4 |
| | Camera calibration API (intrinsics/extrinsics, FOV coverage) | Intrinsics/extrinsics editor, FOV coverage overlay, calibration-target helper | Camera sensors | P4 |
| **Rendering** | RTX real-time / path tracing, materials, lights, HDRI | Render modes: raster / Nyx / Luisa path-trace; material + light + HDRI editors; AOV picker | Nyx, Luisa, pyrender | P4 |
| | NuRec Gaussian splats | 3DGS import + render + collision proxy | Nyx 3DGS support | P4 |
| **Synthetic data** | Replicator (randomizers, annotators, writers), Synthetic Data Recorder | **SDG panel + `genesis_studio.synth` API**: randomizers (pose, material, light, camera, physics params, distractors), annotators (RGB, depth, seg, bbox 2D/3D, normals, flow, keypoints), writers (COCO, KITTI, BOP, HDF5, Zarr, **LeRobot**), using **batch rendering across thousands of envs** | Madrona batch renderer, `n_envs` | P5 |
| | MobilityGen, Grasping SDG, Teleop SDG, Cosmos SDG, Infinigen envs | Navigation trajectory generator, grasp dataset generator, teleop-to-dataset, video-model augmentation hook, procedural environment builder | — | P5 / P8 |
| | Replicator Agent, behavior trees, VLM captioning | Scripted actors via Behaviors + py_trees; VLM captioning writer | — | P5 |
| **Visual scripting** | OmniGraph / Action Graph | **Behaviors first** (Python components on entities, hot-reloaded). **Node graph later**, which *compiles to readable Python*, so no hidden runtime | Command bus, React Flow | P2 (behaviors) / P8 (graph) |
| **Motion generation** | Motion Generation API, cuMotion, PINK IK, diff-drive / Ackermann / holonomic controllers | Planner panel (`plan_path`, OMPL), batched IK, optional cuRobo integration, **trajectory optimization via autodiff**, wheeled-base controllers | IK, path planning, autodiff | P2 / P6 |
| | State machines (py_trees, behavior trees) | py_trees behavior + BT viewer panel | — | P6 |
| **Learning (Isaac Lab)** | RL envs, policy deploy, ONNX, SIL tests | **Train tab**: env builder (obs/action/reward terms from stage), launch rsl_rl / skrl / Eden locally or remotely, live curves, policy playback in viewport, ONNX export, deterministic SIL regression tests via `.gstraj` | Parallel envs, `gs replay` | P6 |
| **Teleop** | Isaac Teleop (XR, retargeting, grippers) | Keyboard/gamepad/SpaceMouse, **WebXR** (Quest browser, no CloudXR), LeRobot leader-follower arms (SO-100/101), hand retargeting, recording to LeRobot datasets | Command bus, IK | P6 |
| **ROS / external** | ROS 2 bridge (clock, TF, sensors, Nav2, MoveIt 2, ros2_control), ZeroMQ bridge | ROS 2 extension (clock, TF, joint_states, sensors, cmd_vel, auto namespaces), ros2_control hardware interface, MoveIt 2 / Nav2 samples, ZeroMQ bridge | rclpy | P7 |
| **Assets** | SimReady library, NVIDIA Asset Browser, asset search | Curated library (Genesis assets + Objaverse/HF imports run through the validator), embedding-based semantic search, tags | — | P8 |
| **Cloud / streaming** | WebRTC livestream, Docker, cloud launch guides | Remote by default (browser), Docker image, one-command cloud launch (SkyPilot), WebRTC for render views | — | P1 (remote) / P8 |
| **Extensions** | Kit extension system, templates, hot reload | Entry-point extensions, `gs-studio new-extension` template, hot reload, registry | — | P1 (host) / P8 (registry) |
| **AI / agents** | MCP server, agent skills | MCP server over the command bus, Claude Code skills, text-to-scene | Command bus | P1 (MCP) / P8 |

---

## 5. Beyond parity (where Genesis Studio can beat Isaac)

1. **Multiphysics authoring.** Soft bodies, granular media, fluids, and cloth coupled with robots, with real material editors. Isaac's deformable support is thin.
2. **Differentiable tooling.** Gradient-based SysID, trajectory optimization, gradient visualization on the stage, and "optimize this parameter" from any inspector field.
3. **Batched-env view.** Grid or overlay of N envs, per-env inspection, heterogeneous env editing, and randomization preview before you train.
4. **Bit-exact replay timeline.** Scrub, compare runs side by side, and "fork from frame" (restore state at t and branch the sim).
5. **Attach mode.** Keep your script and gain a studio. No other sim editor does this cleanly.
6. **Lightweight install.** pip, browser, laptop-to-datacenter, macOS (Metal) included. Isaac requires RTX GPUs and Linux/Windows.

---

## 6. Roadmap

Each phase ends in a shippable release. Scope is ordered by what robotics researchers actually use.

| Phase | Deliverable | Exit criteria |
|---|---|---|
| **P0: Spikes** | Answers to §7 + throwaway prototype: WS server streaming Franka link poses into three.js | Feasibility settled. Architecture confirmed or revised |
| **P1: Editor core (v0.1)** | Shell, viewport, stage tree, inspector, gizmos, undo, play/pause/step/stop, importers (URDF/MJCF/USD/mesh), save/load `.gstudio`, export to Python, console, attach mode, MCP server | Import a Franka, place objects, play, save, export a script that reproduces the scene exactly |
| **P2: Robotics (v0.2)** | Robot/joint inspector, IK poser, gain tuner, assembler, collision tools, Genesis-Ready validator, plots, physics inspector, behaviors, recording + timeline | Tune a new arm's gains and record and replay a pick-and-place without writing code |
| **P3: Multiphysics (v0.3)** | All solver panels, material editors, emitters, coupler settings, particle LOD streaming | Author a robot-pours-liquid / kneads-dough scene entirely in the UI |
| **P4: Sensors & rendering (v0.4)** | Sensor authoring/viz, camera calibration, Nyx/Luisa render viewport, AOVs, 3DGS | Sensor rig with live plots, and a photoreal render of the same view |
| **P5: Data (v0.5)** | SDG panel + API, randomizers, annotators, writers incl. LeRobot, batched rendering | 100k labeled frames from a randomized scene in one job |
| **P6: Learning & teleop (v0.6)** | Train tab, policy playback, ONNX, gradient SysID, trajectory optimization, teleop (WebXR, leader arm), py_trees | Teleop → dataset → train → play the policy back, all from Studio |
| **P7: Integrations (v0.7)** | ROS 2 bridge, ros2_control, MoveIt 2 / Nav2 samples, ZeroMQ | MoveIt 2 plans against a Studio-simulated arm |
| **P8: Ecosystem (v1.0)** | Extension registry, asset library + semantic search, node graph, procedural environments, Docker/cloud, Tauri desktop, collaboration | Third-party extensions exist. Feature parity table above is all ✅ |

---

## 7. Phase 0 spikes (verify before building)

| # | Question | Why it matters |
|---|---|---|
| S1 | Are `gs.options` / morph / material classes introspectable (pydantic-style fields, types, defaults, docs)? | Drives the schema-generated inspector, the biggest leverage point |
| S2 | What exactly does `gs.InteractiveScene` support (add/remove without full rebuild)? | Determines edit-while-playing scope, and how close upstream is to an editor |
| S3 | Warm and cold `scene.build()` latency with fastcache (Franka + 10 objects; 4096 envs; MPM scene) | Edit→Play loop budget |
| S4 | Which properties are settable post-build (pose, DOF state, kp/kv, friction, mass, gravity, materials)? | Live-edit vs ⟳-rebuild badges |
| S5 | Cheapest way to pull per-frame link poses and particle positions to host without a sync stall | Viewport streaming design |
| S6 | Nyx / Luisa / Madrona availability by platform (CUDA, ROCm, Metal) | Render-viewport promises per OS |
| S7 | Is `.gscene` (`scene.export`) stable and complete enough to be an interchange format? | Project-file interop |
| S8 | Can the viewer-plugin / step hooks support attach mode without the native viewer window? | Attach mode feasibility |
| S9 | Is the `gs` CLI extensible via entry points (for `gs studio`)? | Ergonomics, and upstream relationship |

---

## 8. Repo layout (proposed)

```
genesis-studio/
  python/genesis_studio/
    core/          # stage, commands, session, schema introspection
    gsapi/         # sole adapter over genesis-world (version-pinned)
    server/        # transport, RPC, state streaming, WebRTC
    mcp/           # MCP server
    ext/           # first-party extensions: robotics/, physics/, sensors/, synth/, learn/, teleop/, ros2/
    attach.py
  web/             # React client (pnpm workspace)
    shell/ viewport/ panels/ sdk/   # sdk = extension panel API
  skills/          # Claude Code skills
  examples/        # .gstudio sample projects
  tests/           # unit + golden-scene tests against pinned and nightly genesis-world
```

---

## 9. Risks

| Risk | Mitigation |
|---|---|
| **Genesis AI builds its own studio** (well-funded; `InteractiveScene` hints) | Contact the maintainers early. Stay Apache-2.0 and thin. Design `gsapi` hooks as upstreamable PRs. Be the project they'd rather adopt than duplicate |
| **Upstream API churn** (releases every 1–3 weeks) | All Genesis access goes through `gsapi/`. Pin a compatible range. Nightly CI against genesis-world main. Golden-scene tests |
| **Scope**: Isaac Sim has a large team behind it | Phase by researcher value. Every feature is an extension. Parity is the v1.0 target, not the v0.1 target |
| **Particle bandwidth** (millions of MPM/SPH particles) | Server-side decimation/LOD, quantized buffers, fall back to the server-rendered stream |
| **Build latency** kills the edit/play loop | Build cache keyed by document hash, fastcache, maximize live setters (S3/S4) |
| **Naming / trademark**: "Genesis" is Genesis AI's brand | Ask the maintainers before publishing under this name, and keep a fallback name ready |

---

## 10. Immediate next steps

1. Run the P0 spikes S1–S9 against genesis-world v1.5.x (needs a CUDA Linux box for S6, plus local macOS/Metal).
2. Open a GitHub Discussion on genesis-world introducing the project and asking about `InteractiveScene` and plugin hooks.
3. Scaffold the repo (§8) with the P0 prototype: a WS server streaming Franka link poses into a three.js viewport.
