"""Project files: ``my_scene.gstudio/stage.json`` (a directory, so assets and behaviors can live beside it)."""

from __future__ import annotations

import json
from pathlib import Path

from genesis_studio.core.stage import FORMAT_VERSION, Stage

STAGE_FILE = "stage.json"


def stage_path(project: str | Path) -> Path:
    p = Path(project)
    return p if p.suffix == ".json" else p / STAGE_FILE


def save(stage: Stage, project: str | Path) -> Path:
    path = stage_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(stage.to_json(), indent=2, sort_keys=False) + "\n")
    return path


def load(project: str | Path) -> Stage:
    data = json.loads(stage_path(project).read_text())
    version = data.get("format_version", 0)
    if version > FORMAT_VERSION:
        raise ValueError(f"Project format {version} is newer than this Genesis Studio supports ({FORMAT_VERSION})")
    return Stage.model_validate(data)
