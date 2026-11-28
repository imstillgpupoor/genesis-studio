"""The stage: a declarative, JSON-serializable description of a ``gs.Scene``.

The stage stores only the parameters the user set explicitly. Genesis option validators fill in derived fields
(e.g. ``quat`` from ``euler``), so dumping a built option object back into the document would freeze those derived
values. Instantiation goes through :func:`instantiate`, which converts JSON lists back to the tuples Genesis's
strict pydantic models require.
"""

from __future__ import annotations

import copy
import re
import uuid
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

FORMAT_VERSION = 1

# Scene-level option groups the stage can hold, mapped to their ``gs.Scene`` keyword and default type key.
SETTINGS = {
    "sim": ("sim_options", "options.SimOptions"),
    "rigid": ("rigid_options", "options.RigidOptions"),
}


class OptionRef(BaseModel):
    """A Genesis option object by type key plus the parameters set explicitly."""

    type: str
    params: dict[str, Any] = Field(default_factory=dict)


class EntityNode(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str
    morph: OptionRef
    material: OptionRef | None = None
    surface: OptionRef | None = None

    def section(self, section: str) -> OptionRef | None:
        if section not in ("morph", "material", "surface"):
            raise KeyError(section)
        return getattr(self, section)


class Stage(BaseModel):
    format_version: int = FORMAT_VERSION
    settings: dict[str, OptionRef] = Field(default_factory=dict)
    entities: list[EntityNode] = Field(default_factory=list)

    # --- lookup -------------------------------------------------------------------------------------------------
    def entity(self, node_id: str) -> EntityNode:
        for e in self.entities:
            if e.id == node_id:
                return e
        raise KeyError(f"No entity with id {node_id!r}")

    def index_of(self, node_id: str) -> int:
        return next(i for i, e in enumerate(self.entities) if e.id == node_id)

    def unique_name(self, base: str, exclude_id: str | None = None) -> str:
        base = python_identifier(base) or "entity"
        taken = {e.name for e in self.entities if e.id != exclude_id}
        if base not in taken:
            return base
        stem = re.sub(r"_\d+$", "", base)
        n = 1
        while f"{stem}_{n}" in taken:
            n += 1
        return f"{stem}_{n}"

    def setting(self, key: str) -> OptionRef:
        """The settings group, created empty (all Genesis defaults) when absent."""
        if key not in SETTINGS:
            raise KeyError(f"Unknown settings group {key!r}")
        if key not in self.settings:
            self.settings[key] = OptionRef(type=SETTINGS[key][1])
        return self.settings[key]

    def clone(self) -> Stage:
        return self.model_copy(deep=True)

    def to_json(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


def python_identifier(name: str) -> str:
    ident = re.sub(r"\W+", "_", name.strip()).strip("_")
    if ident and ident[0].isdigit():
        ident = "_" + ident
    return ident


def to_genesis_value(value: Any) -> Any:
    """JSON values -> what Genesis's strict pydantic models accept (lists become tuples)."""
    if isinstance(value, list):
        return tuple(to_genesis_value(v) for v in value)
    if isinstance(value, dict):
        return {k: to_genesis_value(v) for k, v in value.items()}
    return value


# Directory of the open project. Relative ``file`` params that exist under it resolve there; anything else is left
# for Genesis to resolve against its bundled assets.
_project_dir: Path | None = None


def set_project_dir(path: str | Path | None) -> None:
    global _project_dir
    _project_dir = Path(path).resolve() if path else None


def resolve_file(value: Any) -> Any:
    if isinstance(value, str) and _project_dir is not None and not Path(value).is_absolute():
        candidate = _project_dir / value
        if candidate.exists():
            return str(candidate)
    return value


def resolved_params(ref: OptionRef) -> dict[str, Any]:
    params = copy.deepcopy(ref.params)
    if "file" in params:
        params["file"] = resolve_file(params["file"])
    return params


def instantiate(ref: OptionRef | None):
    """Build the Genesis option object for ``ref`` (None stays None)."""
    if ref is None:
        return None
    from genesis_studio.core.registry import resolve

    cls = resolve(ref.type)
    return cls(**to_genesis_value(resolved_params(ref)))


def is_stage_morph(ref: OptionRef | None) -> bool:
    """A USD morph adds a whole stage (several entities) through ``scene.add_stage``."""
    return ref is not None and ref.type == "morphs.USD"


def default_stage() -> Stage:
    return Stage(entities=[EntityNode(name="ground", morph=OptionRef(type="morphs.Plane"))])
