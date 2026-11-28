"""Scatter: drop a handful of random objects in front of the robot. Reference for commands + actions.

The command composes core commands into one ``Macro``, so the whole scatter is a single undo step and prints as the
Genesis Python that builds it.
"""

from __future__ import annotations

import random

from genesis_studio.sdk import Action, AddEntity, EntityNode, Extension, ExtensionContext, Macro, OptionRef


def scatter_command(args: dict) -> Macro:
    count = max(1, min(int(args.get("count", 5)), 100))
    shape = args.get("shape", "box")
    rng = random.Random(args.get("seed"))
    x0, x1 = args.get("x", [0.35, 0.7])
    y0, y1 = args.get("y", [-0.3, 0.3])
    size = float(args.get("size", 0.04))
    commands = []
    for i in range(count):
        pos = [round(rng.uniform(x0, x1), 3), round(rng.uniform(y0, y1), 3), round(size / 2 + 0.05 + 0.06 * i, 3)]
        if shape == "sphere":
            morph = OptionRef(type="morphs.Sphere", params={"radius": size / 2, "pos": pos})
        else:
            morph = OptionRef(type="morphs.Box", params={"size": [size] * 3, "pos": pos})
        commands.append(AddEntity(EntityNode(name=f"{shape}", morph=morph)))
    return Macro(commands, label=f"Scatter {count} {shape}es")


class Scatter(Extension):
    id = "genesis.scatter"
    name = "Scatter"
    version = "1.0.0"

    def activate(self, ctx: ExtensionContext) -> None:
        ctx.add_command("scatter", scatter_command)

        async def scatter(args):
            return await ctx.execute(scatter_command(args))

        ctx.add_op("scatter", scatter)
        ctx.add_action(Action(id="scatter", label="Scatter", op="scatter", args={"count": 5},
                              tooltip="Drop 5 random cubes in front of the robot (one undo step)"))
