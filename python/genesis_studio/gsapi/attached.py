"""Attach mode: put the studio on a scene that a user's own script builds and steps.

The script keeps its loop. Studio hooks ``Scene.register_pre_step_callback`` (the mechanism ``gs.InteractiveScene``
uses) and does all of its Genesis work inside that callback, on the script's stepping thread:

* queued Studio requests (live edits, pause/step/reset) run at the start of the next ``scene.step()``;
* pausing vetoes the script's steps, so its loop keeps spinning without advancing the simulation;
* pose frames are published from the callback.

Edits that need a rebuild are refused: the script owns the scene's construction. "Save" snapshots the live scene into
a ``.gstudio`` project, which can then be opened and edited fully with ``gs-studio``.
"""

from __future__ import annotations

import queue
import time
from typing import Any

from genesis_studio.core import registry
from genesis_studio.core.stage import SETTINGS, EntityNode, OptionRef, Stage, to_genesis_value
from genesis_studio.gsapi import geometry
from genesis_studio.gsapi.runtime import Runtime, diff_stages


def _rounded(v: Any) -> Any:
    if isinstance(v, float):
        return round(v, 9)
    if isinstance(v, list):
        return [_rounded(x) for x in v]
    if isinstance(v, dict):
        return {k: _rounded(x) for k, x in v.items()}
    return v


_AUTHORING_KEYS = ["file", "pos", "euler", "size", "radius", "height", "scale", "fixed"]


def _minimal_params(cls, params: dict[str, Any]) -> dict[str, Any]:
    """Drop parameters the others already imply.

    Validators fill in derived fields (a Box's ``lower``/``upper`` from ``pos``/``size``, ``quat`` from ``euler``),
    and a dump includes them. Kept in the stage they would override later edits (moving ``pos`` while ``lower`` and
    ``upper`` still pin the old place), so keep only what is needed to rebuild the same object.
    """

    def build(p):
        # Rounded: rebuilding from derived fields reintroduces float noise (size 0.05 -> 0.050000000000000044).
        return _rounded(cls(**to_genesis_value(p)).model_dump(mode="json"))

    try:
        reference = build(params)
    except Exception:  # noqa: BLE001
        return params
    # Derived fields often come in pairs a validator wants together (a Box's lower/upper), so first try keeping only
    # the authoring keys (what a user would type); then drop whatever single keys are still redundant.
    authored = {k: v for k, v in params.items() if k in _AUTHORING_KEYS}
    try:
        if build(authored) == reference:
            params = authored
    except Exception:  # noqa: BLE001, S110 - some derived field is actually needed; reduce key by key below
        pass
    order = sorted(params, key=lambda k: (k in _AUTHORING_KEYS, _AUTHORING_KEYS.index(k) if k in _AUTHORING_KEYS else 0))
    for key in order:
        trial = {k: v for k, v in params.items() if k != key}
        try:
            if build(trial) == reference:
                params = trial
        except Exception:  # noqa: BLE001, S112 - the key is needed
            continue
    return params


def _option_ref(obj) -> OptionRef | None:
    if obj is None:
        return None
    try:
        key = registry.type_key(type(obj))
    except KeyError:
        return None
    try:
        params = obj.model_dump(mode="json", exclude_defaults=True)
    except Exception:  # noqa: BLE001 - options holding callables can't be dumped; keep the type at least
        return OptionRef(type=key)
    return OptionRef(type=key, params=_minimal_params(type(obj), params))


def stage_from_scene(scene) -> Stage:
    """Best-effort stage describing a scene built by plain Genesis code."""
    stage = Stage()
    # Scene options are resolved (Genesis fills in derived sizes such as max_contacts); copying those into a project
    # would pin them. Keep only the simulation settings a user picks.
    sim = getattr(scene.options, "sim", None)
    if sim is not None:
        params = {k: v for k, v in (_option_ref(sim).params if _option_ref(sim) else {}).items()
                  if k in ("dt", "substeps", "gravity")}
        if params:
            stage.settings["sim"] = OptionRef(type=SETTINGS["sim"][1], params=params)
    for entity in scene.entities:
        morph = _option_ref(getattr(entity, "morph", None))
        if morph is None:
            continue
        stage.entities.append(EntityNode(
            name=entity.name,
            morph=morph,
            material=_option_ref(getattr(entity, "material", None)),
            surface=_option_ref(getattr(entity, "surface", None)),
        ))
    return stage


class AttachedRuntime(Runtime):
    """A Runtime that never owns a thread or builds anything; it rides the user's stepping loop."""

    def __init__(self, scene, frame_hz: float = 60.0):
        super().__init__(backend="attached", frame_hz=frame_hz)
        self.scene = scene
        self.mode = "playing"
        self._pending_steps = 0
        self._started = False

    # The base class starts a thread; attach mode only registers a callback.
    def start(self, timeout: float = 0.0) -> AttachedRuntime:
        if self._started:
            return self
        stage = stage_from_scene(self.scene)
        self.built = stage.clone()
        self.applied = stage.clone()
        self.entity_names = {n.id: [n.name] for n in stage.entities}
        self.generation = 1
        nodes = {n.name: (n.id, n.morph.type) for n in stage.entities}
        self._geometry = geometry.extract(self.scene, nodes, self.generation)
        self.scene.register_pre_step_callback(self._pre_step)
        self._started = True
        self._ready.set()
        return self

    def close(self) -> None:
        callbacks = getattr(self.scene, "_pre_step_callbacks", None)
        if callbacks is not None and self._pre_step in callbacks:
            callbacks.remove(self._pre_step)
        # Fail anything still queued: the script won't step for us anymore.
        while True:
            try:
                item = self._q.get_nowait()
            except queue.Empty:
                break
            if item:
                item[3].set_exception(RuntimeError("Studio detached"))

    def _pre_step(self) -> bool:
        """Runs at the start of every ``scene.step()`` on the script's thread. Returns True to veto the step."""
        while True:
            try:
                item = self._q.get_nowait()
            except queue.Empty:
                break
            if item:
                self._execute(item)
        if self.mode == "paused" and self._pending_steps == 0:
            self._maybe_emit_frame()
            time.sleep(0.005)  # don't let a paused script spin a core
            return True
        if self._pending_steps:
            self._pending_steps -= 1
        self.step_count += 1
        self._frame_dirty = True
        self._maybe_emit_frame()
        return False

    def _sync(self, stage: Stage) -> dict[str, Any]:
        d = diff_stages(self.applied, stage)
        if d.structural:
            raise RuntimeError(
                f"Attach mode can't apply this edit ({d.reason}); the script builds the scene. "
                "Save the scene as a project and open it with gs-studio to edit it fully."
            )
        for node, keys in d.live:
            self._apply_live(node, keys)
        self.applied = stage
        self._frame_dirty = True
        return {"rebuilt": False, "reason": ""}

    def _control(self, action: str, steps: int = 1) -> dict[str, Any]:
        if action == "play":
            self.mode = "playing"
        elif action == "pause":
            self.mode = "paused"
        elif action == "step":
            self.mode = "paused"
            self._pending_steps += max(1, int(steps))
        elif action == "stop":
            self.scene.reset()
            self.mode = "paused"
            self.step_count = 0
        else:
            raise ValueError(f"Unknown action {action!r}")
        self._frame_dirty = True
        self._emit_status()
        return self.status()

    def _build(self, stage: Stage, fresh: bool) -> None:
        raise RuntimeError("Attach mode can't rebuild the scene; the script owns it.")
