# Genesis Studio

Genesis Studio is an open-source studio and scene editor for [Genesis World](https://github.com/Genesis-Embodied-AI/genesis-world), licensed Apache-2.0 like Genesis itself. It is meant as a starting point for teams who want an Isaac Sim–style workflow on Genesis: use it as it is, extend it, or ship your own branded simulator on top of it.

- **An entry point.** `pip install`, run `gs-studio`, import a robot, press Play. Every edit is also a line of Genesis Python, and any project exports to a plain script.
- **Attach mode.** `genesis_studio.attach(scene)` puts the studio on top of the training script you already have.
- **Agent-ready.** `gs-studio mcp` lets Claude Code and other MCP clients build and test scenes through the same undoable command bus.
- **A foundation.** A stable extension SDK (Python ops and commands, web panels, toolbar actions) and **distributions** for shipping your own product without forking.

| You want to… | Read |
|---|---|
| Try it | [Getting started](getting-started.md) |
| Learn the editor | [The editor](guide/editor.md) |
| Keep your own training loop | [Attach to a script](guide/attach.md) |
| Let an agent build scenes | [Agents (MCP)](guide/mcp.md) |
| Add your own tools | [Extensions](extending/extensions.md) |
| Ship your own simulator | [Distributions](extending/distributions.md) |
| Understand the internals | [Architecture](architecture.md) |

!!! note "Status"
    Genesis Studio is pre-release (`0.1.0.dev0`). It is tested on macOS with the CPU and Metal backends. CUDA/Linux is the main target for training and is being validated. The roadmap is in `PLAN.md` at the repository root.
