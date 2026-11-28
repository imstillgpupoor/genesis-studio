"""The runtime: one thread that owns Genesis, builds the stage, steps it, and streams poses.

Every Genesis call happens on this thread. Other threads talk to it through :meth:`Runtime.submit`, which returns a
``concurrent.futures.Future``. Rebuilds go through ``gs.InteractiveScene`` so the scene object is rebuilt in place and
unchanged entities reuse their resolved descriptions (no re-parsing of assets).

Lifecycle (mirrors Isaac Sim's Stop / Play / Pause):

* ``edit``    - the scene sits at its initial state; edits apply live or trigger a rebuild.
* ``playing`` - stepping in real time. A snapshot taken at Play is what Stop returns to.
* ``paused``  - holding the current simulated state.

Edits during play: live parameters apply immediately and are re-applied after Stop restores the snapshot;
structural edits stop the simulation and rebuild.
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import os
import queue
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from genesis_studio.core.commands import LIVE_PARAMS
from genesis_studio.core.stage import SETTINGS, EntityNode, Stage, instantiate, is_stage_morph
from genesis_studio.gsapi import geometry

EventFn = Callable[[str, Any], None]


@dataclass
class StageDiff:
    structural: bool = False
    settings_changed: bool = False
    reason: str = ""
    live: list[tuple[EntityNode, set[str]]] = field(default_factory=list)


def _section_diff(old, new) -> tuple[bool, set[str]]:
    """(structural, changed param keys) between two OptionRefs of one section."""
    if old is None and new is None:
        return False, set()
    if (old is None) != (new is None) or old.type != new.type:
        return True, set()
    keys = {k for k in set(old.params) | set(new.params) if old.params.get(k) != new.params.get(k)}
    return False, keys


def diff_stages(old: Stage, new: Stage) -> StageDiff:
    d = StageDiff()
    if old.settings != new.settings:
        return StageDiff(structural=True, settings_changed=True, reason="scene settings changed")
    if [e.id for e in old.entities] != [e.id for e in new.entities]:
        return StageDiff(structural=True, reason="entities added, removed or reordered")
    for o, n in zip(old.entities, new.entities):
        if o.name != n.name:
            return StageDiff(structural=True, reason=f"{o.name} renamed")
        live_keys: set[str] = set()
        if is_stage_morph(n.morph) and o != n:
            return StageDiff(structural=True, reason=f"USD stage {n.name} changed")
        for section in ("morph", "material", "surface"):
            structural, keys = _section_diff(o.section(section), n.section(section))
            if structural:
                return StageDiff(structural=True, reason=f"{n.name}.{section} changed type")
            for k in keys:
                # Clearing a live param back to its default is rare; rebuild to stay exact.
                if (section, k) not in LIVE_PARAMS or k not in n.section(section).params:
                    return StageDiff(structural=True, reason=f"{n.name}.{section}.{k} needs a rebuild")
                live_keys.add(f"{section}.{k}")
        if live_keys:
            d.live.append((n, live_keys))
    return d


def _norm(path) -> str | None:
    return os.path.realpath(path) if isinstance(path, str) else None


class Runtime:
    def __init__(self, backend: str = "cpu", on_event: EventFn | None = None, frame_hz: float = 60.0):
        self.backend = backend
        self.on_event: EventFn = on_event or (lambda kind, payload: None)
        self.frame_dt = 1.0 / frame_hz
        self._q: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="genesis-runtime", daemon=True)
        self._closing = threading.Event()
        self._ready = threading.Event()
        self._init_error: BaseException | None = None

        self.scene = None
        self.iscene = None
        self.built: Stage | None = None  # stage as of the last (re)build: what entity specs were made from
        self.applied: Stage | None = None  # built + live edits: what the running scene reflects
        self.mode = "edit"
        self.generation = 0
        self.step_count = 0
        self.building = False
        self.last_build_s: float | None = None
        self.last_error: str | None = None
        self._snapshot = None
        self._live_during_play: set[str] = set()
        self._frame_dirty = True
        self._last_frame_t = 0.0
        self._geometry: tuple[dict, bytes] | None = None
        self.entity_names: dict[str, list[str]] = {}

    # ------------------------------------------------------------------ thread plumbing
    def start(self, timeout: float = 120.0) -> Runtime:
        if not self._thread.is_alive() and not self._ready.is_set():
            self._thread.start()
        self._ready.wait(timeout)
        if self._init_error is not None:
            raise RuntimeError(f"Genesis failed to initialize: {self._init_error}") from self._init_error
        return self

    def close(self) -> None:
        self._closing.set()
        self._q.put(None)
        self._thread.join(timeout=10)

    def submit(self, fn: Callable[..., Any], *args, **kwargs) -> concurrent.futures.Future:
        fut: concurrent.futures.Future = concurrent.futures.Future()
        self._q.put((fn, args, kwargs, fut))
        return fut

    def call(self, fn: Callable[..., Any], *args, timeout: float | None = 600, **kwargs) -> Any:
        """Blocking submit, for tests and scripts."""
        return self.submit(fn, *args, **kwargs).result(timeout)

    def _run(self) -> None:
        try:
            import genesis as gs

            if not getattr(gs, "_initialized", False):
                gs.init(backend=getattr(gs, self.backend), logging_level="warning")
        except BaseException as e:  # noqa: BLE001
            self._init_error = e
            self._ready.set()
            return
        self._ready.set()

        next_step_t = time.perf_counter()
        while not self._closing.is_set():
            playing = self.mode == "playing" and self.scene is not None
            timeout = max(0.0, next_step_t - time.perf_counter()) if playing else self.frame_dt
            try:
                item = self._q.get(timeout=timeout)
            except queue.Empty:
                item = False
            if item is None:
                break
            if item:
                self._execute(item)
                continue  # drain the queue before stepping
            if playing and time.perf_counter() >= next_step_t:
                try:
                    self.scene.step()
                    self.step_count += 1
                    self._frame_dirty = True
                except Exception as e:  # noqa: BLE001
                    self.mode = "paused"
                    self._error(f"Simulation step failed: {e}")
                next_step_t = max(next_step_t + self.scene.dt, time.perf_counter() - 0.1)
            elif not playing:
                next_step_t = time.perf_counter()
            self._maybe_emit_frame()

    def _execute(self, item) -> None:
        fn, args, kwargs, fut = item
        if not fut.set_running_or_notify_cancel():
            return
        try:
            fut.set_result(fn(*args, **kwargs))
        except BaseException as e:  # noqa: BLE001
            fut.set_exception(e)
        self._maybe_emit_frame()

    def _maybe_emit_frame(self, force: bool = False) -> None:
        now = time.perf_counter()
        if self.scene is None or self.building:
            return
        if force or (self._frame_dirty and now - self._last_frame_t >= self.frame_dt) or now - self._last_frame_t > 1.0:
            self.on_event("poses", geometry.pose_frame(self.scene, self.generation, self.step_count))
            self._frame_dirty = False
            self._last_frame_t = now

    def _error(self, message: str) -> None:
        self.last_error = message
        self.on_event("error", message)
        self._emit_status()

    def status(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "generation": self.generation,
            "step": self.step_count,
            "t": round(self.step_count * self.scene.dt, 6) if self.scene is not None else 0.0,
            "dt": self.scene.dt if self.scene is not None else None,
            "building": self.building,
            "lastBuildSeconds": self.last_build_s,
            "lastError": self.last_error,
            "backend": self.backend,
        }

    def _emit_status(self) -> None:
        self.on_event("status", self.status())

    @property
    def geometry_message(self) -> tuple[dict, bytes] | None:
        return self._geometry

    # ------------------------------------------------------------------ public API (thread-safe)
    def sync(self, stage: Stage) -> concurrent.futures.Future:
        """Make the running scene reflect ``stage``. Resolves to ``{"rebuilt": bool, "reason": str}``."""
        return self.submit(self._sync, stage.clone())

    def control(self, action: str, steps: int = 1) -> concurrent.futures.Future:
        return self.submit(self._control, action, steps)

    def entity_state(self, node_id: str) -> concurrent.futures.Future:
        """Base pose and joint positions of the entities a stage node produced."""
        return self.submit(self._entity_state, node_id)

    def preview_transform(self, entity_name: str, pos, quat) -> concurrent.futures.Future:
        """Move an entity without touching the document (gizmo drag preview)."""
        return self.submit(self._preview_transform, entity_name, pos, quat)

    # ------------------------------------------------------------------ runtime-thread implementations
    def _scene_kwargs(self, stage: Stage) -> dict[str, Any]:
        kwargs: dict[str, Any] = {"show_viewer": False}
        for key, (kwarg, _default) in SETTINGS.items():
            if key in stage.settings:
                kwargs[kwarg] = instantiate(stage.settings[key])
        return kwargs

    def _sync(self, stage: Stage) -> dict[str, Any]:
        if self.scene is None or self.built is None:
            self._build(stage, fresh=True)
            return {"rebuilt": True, "reason": "initial build"}
        d = diff_stages(self.applied, stage)
        if d.structural:
            if self.mode != "edit":
                self._stop(reapply=False)
                self.on_event("log", f"# stopped: {d.reason}")
            self._build(stage, fresh=False)
            return {"rebuilt": True, "reason": d.reason}
        for node, keys in d.live:
            self._apply_live(node, keys)
            if self.mode != "edit":
                self._live_during_play.add(node.id)
        self.applied = stage
        self._frame_dirty = True
        return {"rebuilt": False, "reason": ""}

    def _entity(self, name: str):
        for e in self.scene.entities:
            if e.name == name:
                return e
        raise KeyError(f"No built entity named {name!r}")

    def _apply_live(self, node: EntityNode, keys: set[str]) -> None:
        entity = self._entity(node.name)
        morph = instantiate(node.morph)
        if "morph.pos" in keys:
            entity.set_pos(morph.pos)
        if "morph.quat" in keys or "morph.euler" in keys:
            entity.set_quat(morph.quat)
        if "material.friction" in keys:
            entity.set_friction(node.material.params["friction"])

    def _build(self, stage: Stage, fresh: bool) -> None:
        import genesis as gs
        from genesis.engine.interactive_scene import InteractiveScene

        self.building = True
        self._emit_status()
        t0 = time.perf_counter()
        try:
            if fresh:
                if self.scene is not None:
                    with contextlib.suppress(Exception):  # a half-built scene may not tear down cleanly
                        self.scene.destroy()
                scene = gs.Scene(**self._scene_kwargs(stage))
                for node in stage.entities:
                    kwargs = {
                        "morph": instantiate(node.morph),
                        "material": instantiate(node.material),
                        "surface": instantiate(node.surface),
                    }
                    if is_stage_morph(node.morph):
                        scene.add_stage(**kwargs)
                    else:
                        scene.add_entity(**kwargs, name=node.name)
                scene.build()
                self.scene, self.iscene = scene, InteractiveScene(scene)
            else:
                built_by_id = {n.id: n for n in self.built.entities}
                current = {e.name: e for e in self.scene.entities}
                entities_kwargs: dict[str, dict[str, Any]] = {}
                for node in stage.entities:
                    prev, ent = built_by_id.get(node.id), current.get(node.name)
                    if prev is not None and ent is not None and prev == node and not is_stage_morph(node.morph):
                        entities_kwargs[node.name] = {"spec": ent.spec}  # identity => description reused
                    else:
                        entities_kwargs[node.name] = {
                            "morph": instantiate(node.morph),
                            "material": instantiate(node.material),
                            "surface": instantiate(node.surface),
                        }
                self.iscene.rebuild(
                    # Always fresh options: rebuilding with the resolved ones keeps sizes Genesis derived for the
                    # old scene (e.g. max_contacts=0 for a ground-only scene), which breaks once contacts appear.
                    scene_kwargs=self._scene_kwargs(stage),
                    entities_kwargs=entities_kwargs,
                )
                self.scene.step()  # InteractiveScene applies the queued rebuild and vetoes the advance
        except Exception as e:
            self.building = False
            detail = str(e).strip().splitlines()
            self.last_error = f"Build failed: {detail[-1] if detail else type(e).__name__}"
            traceback.print_exc()
            self._recover()
            raise RuntimeError(self.last_error) from e
        self.building = False
        self.last_build_s = round(time.perf_counter() - t0, 3)
        self.last_error = None
        self.built = stage.clone()
        self.applied = stage.clone()
        self.mode = "edit"
        self.step_count = 0
        self._snapshot = None
        self._live_during_play.clear()
        self.generation += 1
        self.entity_names = self._map_entities(stage)
        nodes = {name: (n.id, n.morph.type) for n in stage.entities for name in self.entity_names.get(n.id, [])}
        self._geometry = geometry.extract(self.scene, nodes, self.generation)
        self.on_event("geometry", self._geometry)
        self._emit_status()
        self._maybe_emit_frame(force=True)

    def _map_entities(self, stage: Stage) -> dict[str, list[str]]:
        """Stage node id -> names of the built entities it produced (a USD stage produces several).

        Entities are built in stage order. A plain entity is found by its name; a USD node owns the run of entities
        that follow it and were loaded from the same USD file.
        """
        built = list(self.scene.entities)
        out: dict[str, list[str]] = {}
        i = 0
        for node in stage.entities:
            if not is_stage_morph(node.morph):
                while i < len(built) and built[i].name != node.name:
                    i += 1
                out[node.id] = [built[i].name] if i < len(built) else []
                i += 1
                continue
            stage_file = _norm(instantiate(node.morph).file)
            names = []
            while i < len(built) and _norm(getattr(getattr(built[i], "morph", None), "file", None)) == stage_file:
                names.append(built[i].name)
                i += 1
            out[node.id] = names
        return out

    def _recover(self) -> None:
        """After a failed build, rebuild the last good stage from scratch so the editor keeps working."""
        good = self.built
        if good is None:
            self.scene = self.iscene = None
            self._emit_status()
            return
        try:
            self.built = None
            self._build(good, fresh=True)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            self.scene = self.iscene = None
            self._emit_status()

    def _control(self, action: str, steps: int = 1) -> dict[str, Any]:
        if self.scene is None:
            raise RuntimeError("Scene is not built")
        if action == "play":
            if self.mode == "edit":
                self._snapshot = self.scene.get_state()
            self.mode = "playing"
        elif action == "pause":
            if self.mode == "playing":
                self.mode = "paused"
        elif action == "step":
            if self.mode == "edit":
                self._snapshot = self.scene.get_state()
            self.mode = "paused"
            for _ in range(max(1, int(steps))):
                self.scene.step()
                self.step_count += 1
        elif action == "stop":
            self._stop(reapply=True)
        else:
            raise ValueError(f"Unknown action {action!r}")
        self._frame_dirty = True
        self._emit_status()
        return self.status()

    def _stop(self, reapply: bool) -> None:
        if self.mode == "edit":
            return
        if self._snapshot is not None:
            self.scene.reset(state=self._snapshot)
        if reapply:
            for node in self.applied.entities:
                if node.id in self._live_during_play:
                    self._apply_live(node, {"morph.pos", "morph.quat", "material.friction"} & self._live_keys(node))
        self._live_during_play.clear()
        self._snapshot = None
        self.mode = "edit"
        self.step_count = 0
        self._frame_dirty = True

    @staticmethod
    def _live_keys(node: EntityNode) -> set[str]:
        keys = {"morph.pos", "morph.quat"}
        if node.material is not None and "friction" in node.material.params:
            keys.add("material.friction")
        return keys

    def _entity_state(self, node_id: str) -> list[dict[str, Any]]:
        names = self.entity_names.get(node_id)
        if names is None:
            raise KeyError(f"No built entity for node {node_id!r}")
        out = []
        for name in names:
            e = self._entity(name)
            state: dict[str, Any] = {
                "entity": name,
                "pos": [round(float(v), 6) for v in e.get_pos().cpu().numpy().reshape(-1)[:3]],
                "quat": [round(float(v), 6) for v in e.get_quat().cpu().numpy().reshape(-1)[:4]],
            }
            if getattr(e, "n_dofs", 0):
                state["dofs"] = [round(float(v), 6) for v in e.get_dofs_position().cpu().numpy().reshape(-1)]
                state["joints"] = [j.name for j in e.joints if j.n_dofs > 0]
            out.append(state)
        return out

    def _preview_transform(self, entity_name: str, pos, quat) -> None:
        entity = self._entity(entity_name)
        entity.set_pos(tuple(float(v) for v in pos))
        entity.set_quat(tuple(float(v) for v in quat))
        self._frame_dirty = True
