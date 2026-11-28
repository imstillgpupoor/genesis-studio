"""Attach Genesis Studio to your own script.

    python examples/attach_demo.py [--port 8768]

The script builds and steps the scene as usual. One line gives it a studio: the browser shows the live simulation,
and you can pause, step, reset, move objects, and save a snapshot as a .gstudio project.
"""

import argparse
import math

import genesis as gs

import genesis_studio


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8768)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    gs.init(backend=gs.cpu, logging_level="warning")
    scene = gs.Scene(show_viewer=False, sim_options=gs.options.SimOptions(dt=0.01))
    scene.add_entity(gs.morphs.Plane(), name="ground")
    franka = scene.add_entity(gs.morphs.MJCF(file="xml/franka_emika_panda/panda.xml"), name="franka")
    for i in range(3):
        scene.add_entity(gs.morphs.Box(size=(0.04, 0.04, 0.04), pos=(0.5, -0.1 + 0.1 * i, 0.02)), name=f"cube_{i}")
    scene.build()

    studio = genesis_studio.attach(scene, port=args.port, open_browser=not args.no_browser)

    # Your own control loop, unchanged: wave the first joint.
    home = [0.0, -0.4, 0.0, -2.2, 0.0, 1.9, 0.8, 0.04, 0.04]
    franka.set_dofs_position(home)
    t = 0
    try:
        while True:
            target = list(home)
            target[0] = 0.8 * math.sin(t * 0.01)
            franka.control_dofs_position(target)
            scene.step()
            t += 1
    except KeyboardInterrupt:
        pass
    finally:
        studio.close()


if __name__ == "__main__":
    main()
