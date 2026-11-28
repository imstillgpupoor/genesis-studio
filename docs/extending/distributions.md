# Distributions

A distribution is your own simulator product built on Genesis Studio: its own name, accent color, logo, chosen extensions and command. You don't need to fork anything.

```bash
gs-studio new-distribution "acme sim"
pip install -e acme-sim
acme-sim                       # Genesis Studio, branded "Acme Sim", with Acme's extensions
```

```python
# acme_sim/__init__.py
from pathlib import Path
from genesis_studio.cli import run
from genesis_studio.sdk import Distribution

DISTRIBUTION = Distribution(
    name="Acme Sim",
    tagline="Simulation workbench",
    accent="#d9642b",
    logo=Path(__file__).parent / "logo.svg",
    extensions=("genesis.scene-stats", "acme.tools"),   # None = every installed extension
    default_project=None,                                # opened when no project is given
)

def main():
    run(DISTRIBUTION)
```

`run()` accepts the same arguments and subcommands as `gs-studio` (`--backend`, `--port`, `mcp`, …). Pin the Genesis Studio versions you test against in your `pyproject.toml`, and list your extensions as dependencies.
