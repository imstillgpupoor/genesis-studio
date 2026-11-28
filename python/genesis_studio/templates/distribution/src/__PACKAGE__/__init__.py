"""__TITLE__: a Genesis Studio distribution."""

from __future__ import annotations

from pathlib import Path

from genesis_studio.cli import run
from genesis_studio.sdk import Distribution

HERE = Path(__file__).parent

DISTRIBUTION = Distribution(
    name="__TITLE__",
    tagline="Simulation workbench",
    accent="#d9642b",
    logo=HERE / "logo.svg",
    # Extension ids to load; None loads every installed extension.
    extensions=("genesis.scene-stats", "genesis.scatter"),
)


def main() -> None:
    run(DISTRIBUTION)
