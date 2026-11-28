"""Use a scene authored in the studio from your own code.

    import genesis as gs
    import genesis_studio

    gs.init()
    scene, entities = genesis_studio.load_project("examples/tiago_dual.gstudio")
    scene.build(n_envs=1024)          # your choice of envs, backend, viewer...
    robot = entities["tiago"]

The scene is plain Genesis (nothing of the studio stays attached), built exactly as the studio builds it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from genesis_studio.core import project
from genesis_studio.core.stage import SETTINGS, Stage, instantiate, is_stage_morph, set_project_dir


def scene_kwargs(stage: Stage, **overrides: Any) -> dict[str, Any]:
    """``gs.Scene(...)`` keyword arguments for the stage's settings, plus any overrides (e.g. show_viewer)."""
    kwargs: dict[str, Any] = {}
    for key, (kwarg, _default) in SETTINGS.items():
        if key in stage.settings:
            kwargs[kwarg] = instantiate(stage.settings[key])
    kwargs.update(overrides)
    return kwargs


def build_scene(stage: Stage, **scene_overrides: Any):
    """An unbuilt ``gs.Scene`` holding the stage's entities, and ``{name: entity}`` (a USD stage maps its node name
    to the list of entities it added)."""
    import genesis as gs

    scene = gs.Scene(**scene_kwargs(stage, **scene_overrides))
    entities: dict[str, Any] = {}
    for node in stage.entities:
        kwargs = {
            "morph": instantiate(node.morph),
            "material": instantiate(node.material),
            "surface": instantiate(node.surface),
        }
        if is_stage_morph(node.morph):
            entities[node.name] = scene.add_stage(**kwargs)
        else:
            entities[node.name] = scene.add_entity(**kwargs, name=node.name)
    return scene, entities


def load_project(path: str | Path, **scene_overrides: Any):
    """Load a ``.gstudio`` project into an unbuilt ``gs.Scene``. Returns ``(scene, entities_by_name)``.

    Call ``gs.init()`` first. Relative asset paths resolve against the project folder.
    """
    set_project_dir(path)
    return build_scene(project.load(path), **scene_overrides)
