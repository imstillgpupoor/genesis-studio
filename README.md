# Genesis Studio

**The open-source studio and scene editor for [Genesis World](https://github.com/Genesis-Embodied-AI/genesis-world). Start here to build your own Isaac Sim alternative.**

> **Status: planning.** Nothing is installable yet. The design and roadmap are in [PLAN.md](PLAN.md).

Genesis World gives you a fast, differentiable, multiphysics simulator with a Python API. Genesis Studio adds the editor that has been missing: import a robot, lay out a scene, press Play, tune it, record it. Every click is also a line of Python you can keep.

```bash
pip install genesis-studio   # planned
gs-studio                    # opens in your browser, local or over SSH
```

## What it will be

- **An entrypoint into simulation.** A stage tree, inspector, gizmos, play/step/stop, and importers for URDF, MJCF, USD, and meshes. The GUI comes first, and Python is always there: every edit shows up as `gs` code, and any project exports to a plain script.
- **Attach mode.** `genesis_studio.attach(scene)` puts the studio on top of the training script you already have.
- **A foundation for your own product.** A stable extension SDK (Python + web) and **distributions**: ship `your-sim` as Genesis Studio core plus your own extensions, branding, and layout, with no fork required.
- **What Genesis does best.** Multiphysics authoring (rigid, MPM, SPH, PBD, FEM), differentiable tools (gradient-based system identification, trajectory optimization), views over thousands of batched envs, and bit-exact replay.
- **Remote-first.** The UI runs in a browser, the GPU can be anywhere, and it works on macOS (Metal).

The roadmap follows NVIDIA Isaac Sim's feature set area by area. See the [parity matrix](PLAN.md#5-parity-matrix-isaac-sim-62--genesis-studio). Tracks marked **Open** are designed for community and partner teams to own.

## Contributing

The project is just starting, and early design feedback is the most useful contribution right now: open an issue or discussion about [PLAN.md](PLAN.md). Contribution guidelines (DCO sign-off, no CLA) are coming.

## License

[Apache-2.0](LICENSE), the same license as genesis-world.

Genesis Studio is an independent project. It is not affiliated with or endorsed by Genesis AI or NVIDIA. "Isaac Sim" is a trademark of NVIDIA Corporation and is used here only for comparison.
