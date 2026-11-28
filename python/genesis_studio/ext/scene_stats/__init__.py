"""Scene stats: a panel showing what the live scene is made of. Reference for panels + ops + ``with_scene``."""

from __future__ import annotations

from pathlib import Path

from genesis_studio.sdk import Extension, ExtensionContext, Panel


def _stats(scene) -> dict:
    if scene is None:
        return {"built": False}
    solver = scene.sim.rigid_solver
    entities = list(scene.entities)
    return {
        "built": True,
        "entities": len(entities),
        "links": int(solver.n_links) if solver.is_active else 0,
        "dofs": int(solver.n_dofs) if solver.is_active else 0,
        "geoms": int(solver.n_geoms) if solver.is_active else 0,
        "dt": float(scene.dt),
        "envs": int(scene.n_envs),
        "per_entity": [
            {"name": e.name, "links": len(getattr(e, "links", [])), "dofs": int(getattr(e, "n_dofs", 0))}
            for e in entities
        ],
    }


class SceneStats(Extension):
    id = "genesis.scene-stats"
    name = "Scene stats"
    version = "1.0.0"

    def activate(self, ctx: ExtensionContext) -> None:
        async def stats(_args):
            return await ctx.with_scene(_stats)

        ctx.add_op("stats", stats)
        ctx.add_panel(Panel(id="stats", title="Stats", script=Path(__file__).parent / "panel.js", location="right"))
