"""Stage -> readable Genesis Python. "Every click is a line of Python."""

from __future__ import annotations

from typing import Any

from genesis_studio.core.stage import (
    SETTINGS,
    EntityNode,
    OptionRef,
    Stage,
    is_stage_morph,
    python_identifier,
    resolved_params,
)


def py_value(value: Any) -> str:
    """Python literal for a JSON value, using tuples for sequences (Genesis's strict models want tuples)."""
    if isinstance(value, list):
        inner = ", ".join(py_value(v) for v in value)
        return f"({inner},)" if len(value) == 1 else f"({inner})"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k!r}: {py_value(v)}" for k, v in value.items()) + "}"
    if isinstance(value, float):
        return repr(round(value, 6))
    return repr(value)


def option_expr(ref: OptionRef) -> str:
    # Project-relative files become absolute so the exported script runs from anywhere.
    args = ", ".join(f"{k}={py_value(v)}" for k, v in resolved_params(ref).items())
    return f"gs.{ref.type}({args})"


def entity_var(node: EntityNode) -> str:
    return python_identifier(node.name) or "entity"


def add_entity_call(node: EntityNode) -> str:
    parts = [option_expr(node.morph)]
    if node.material is not None:
        parts.append(f"material={option_expr(node.material)}")
    if node.surface is not None:
        parts.append(f"surface={option_expr(node.surface)}")
    if is_stage_morph(node.morph):
        return f"scene.add_stage({', '.join(parts)})"  # a USD stage adds one entity per body; it takes no name
    parts.append(f"name={node.name!r}")
    return f"scene.add_entity({', '.join(parts)})"


def scene_kwargs_lines(stage: Stage, show_viewer: str = "show_viewer") -> list[str]:
    lines = []
    for key, (kwarg, _default) in SETTINGS.items():
        ref = stage.settings.get(key)
        if ref is not None and ref.params:
            lines.append(f"{kwarg}={option_expr(ref)},")
    lines.append(f"show_viewer={show_viewer},")
    return lines


def export_script(stage: Stage, title: str = "untitled", backend: str = "cpu") -> str:
    """A standalone script that rebuilds the stage with plain Genesis, no Studio required."""
    out = [
        f'"""{title}: exported from Genesis Studio.',
        "",
        "Rebuilds the scene with plain Genesis World. Run it directly, or import build_scene() from your own code.",
        '"""',
        "",
        "import genesis as gs",
        "",
        "",
        "def build_scene(show_viewer=True):",
        "    scene = gs.Scene(",
    ]
    out += [f"        {line}" for line in scene_kwargs_lines(stage)]
    out.append("    )")
    for node in stage.entities:
        out.append(f"    {entity_var(node)} = {add_entity_call(node)}")
    out += [
        "    scene.build()",
        "    return scene",
        "",
        "",
        'if __name__ == "__main__":',
        f"    gs.init(backend=gs.{backend})",
        "    scene = build_scene()",
        "    for _ in range(1000):",
        "        scene.step()",
        "",
    ]
    return "\n".join(out)
