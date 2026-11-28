"""TIAGo Dual demo: a mobile bimanual robot driven by a plain Genesis control loop, with the studio attached.

    python examples/tiago_dual_demo.py [--port 8772] [--no-browser]

The scene comes from examples/tiago_dual.gstudio (edit it in gs-studio); this script only adds behaviour:
lift the torso, drive to the bench, reach with both arms, open and close the grippers, then wave. The choreography
is keyed to Genesis's own step counter, so Studio's Pause / Step freeze and advance it exactly.
"""

import argparse
import itertools
import time
from pathlib import Path

import genesis as gs
import numpy as np

import genesis_studio

PROJECT = Path(__file__).parent / "tiago_dual.gstudio"

# Arm poses (joints 1-7). Found by a forward-kinematics search over the shoulder and elbow joints, which mirror (the same
# values give mirror-image hands), then checked in simulation against PAL's real actuator torque limits:
#   REST   upper arms down, forearms level, hands forward of the waist
#   REACH  both hands 0.69 m forward, just above the bench
#   WAVE   elbow up, hand beside the head (the upper arm stays below horizontal: lifting it overhead would need more
#          than the shoulder's 43 N·m)
REST = np.array([1.45, 1.30, 0.0, 1.32, 0.0, 0.21, 0.0])
REACH = np.array([1.54, 0.36, 0.0, 0.68, 0.0, 0.0, 0.0])
WAVE = np.array([0.86, 0.25, 0.0, 1.94, 0.0, 0.0, 0.0])
PULL = np.array([1.54, 0.40, 0.0, 1.70, 0.0, 0.0, 0.0])  # via pose: hands drawn in and up, clear of the bench

# (time, pose) keyframes, eased between. The right arm adds a wave at the end.
BOTH_ARMS = [(0.0, REST), (4.0, REST), (4.9, PULL), (6.1, REACH), (7.6, REACH), (8.3, PULL), (9.1, REST)]
RIGHT_ARM = BOTH_ARMS + [(9.3, REST), (10.4, WAVE), (12.0, WAVE), (12.9, REST)]
LOOP_S = 13.0


def smooth(t, t0, t1):
    """0 before t0, 1 after t1, smoothstep between."""
    x = np.clip((t - t0) / (t1 - t0), 0.0, 1.0)
    return x * x * (3 - 2 * x)


def keyframes(frames, t):
    """Pose at time t: hold the first/last keyframe outside the range, smoothstep between neighbours."""
    if t <= frames[0][0]:
        return frames[0][1].copy()
    for (t0, a), (t1, b) in itertools.pairwise(frames):
        if t <= t1:
            return a + (b - a) * smooth(t, t0, t1)
    return frames[-1][1].copy()


def choreography(t):
    """Targets at loop time t (seconds). Transitions are paced to what PAL's actuator torque limits can follow."""
    left = keyframes(BOTH_ARMS, t)
    right = keyframes(RIGHT_ARM, t)
    wave = smooth(t, 9.3, 10.4) - smooth(t, 12.0, 12.9)
    right[5] += 0.55 * np.sin(2 * np.pi * 1.4 * (t - 10.4)) * smooth(t, 10.2, 10.6) * wave  # the wrist waves
    grip = 0.045 * (smooth(t, 5.6, 6.1) - smooth(t, 6.9, 7.4))  # open, then close
    drive = smooth(t, 1.6, 2.1) - smooth(t, 3.3, 3.8)  # wheel speed profile
    return {
        "torso": 0.30 * smooth(t, 0.2, 1.6),
        # Look ahead while driving, down at the bench while reaching, toward the waving hand at the end.
        "head": [-0.45 * wave, -0.35 * smooth(t, 2.0, 3.0) * (1 - wave) + 0.15 * wave],
        "left": left,
        "right": right,
        "grip": grip,
        "wheels": 2.4 * drive,  # ~0.3 m: the resting grippers stop short of the bench
    }


class RealTimeClock:
    """Pace a stepping loop so simulated time advances at ``speed`` x wall time.

    Paused steps (the studio vetoes them) don't advance the simulation, so the clock re-anchors instead of letting
    the loop sprint to catch up after a pause. Falling far behind (a slow machine) also re-anchors.
    """

    def __init__(self, dt: float, speed: float = 1.0):
        self.dt, self.speed = dt, speed
        self.anchor_wall, self.anchor_step = time.perf_counter(), None

    def tick(self, step: int) -> None:
        now = time.perf_counter()
        if self.anchor_step is None or step <= self.anchor_step:
            self.anchor_wall, self.anchor_step = now, step  # start, paused, or reset
            return
        ahead = self.anchor_wall + (step - self.anchor_step) * self.dt / self.speed - now
        if ahead > 0:
            time.sleep(ahead)
        elif ahead < -0.25:
            self.anchor_wall, self.anchor_step = now, step


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8772)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--paused", action="store_true", help="Start paused; press Play in the studio")
    parser.add_argument("--speed", type=float, default=1.0, help="Simulated seconds per wall-clock second")
    args = parser.parse_args()

    gs.init(backend=gs.cpu, logging_level="warning")
    scene, entities = genesis_studio.load_project(PROJECT, show_viewer=False)
    scene.build()
    tiago = entities["tiago"]

    def dofs(prefix):
        return [i for j in tiago.joints if j.name.startswith(prefix) for i in j.dofs_idx_local]

    torso, head = dofs("torso_lift"), dofs("head_")
    left, right = dofs("arm_left_"), dofs("arm_right_")
    grippers = dofs("gripper_")
    wheels = dofs("wheel_")
    start = scene.get_state()

    def pose_home():
        q = tiago.get_dofs_position().cpu().numpy()
        q[left], q[right] = REST, REST
        tiago.set_dofs_position(q)

    pose_home()
    studio = genesis_studio.attach(scene, port=args.port, open_browser=not args.no_browser, paused=args.paused)
    dt = scene.dt
    loop_start = scene.sim.cur_step_global
    clock = RealTimeClock(dt, args.speed)
    try:
        while True:
            t = (scene.sim.cur_step_global - loop_start) * dt
            if t >= LOOP_S:
                scene.reset(state=start)
                pose_home()
                loop_start = scene.sim.cur_step_global
                t = 0.0
            c = choreography(t)
            tiago.control_dofs_position(np.array([c["torso"]]), torso)
            tiago.control_dofs_position(np.array(c["head"]), head)
            tiago.control_dofs_position(c["left"], left)
            tiago.control_dofs_position(c["right"], right)
            tiago.control_dofs_position(np.full(len(grippers), c["grip"]), grippers)
            tiago.control_dofs_velocity(np.full(len(wheels), c["wheels"]), wheels)
            scene.step()
            clock.tick(scene.sim.cur_step_global)
    except KeyboardInterrupt:
        pass
    finally:
        studio.close()


if __name__ == "__main__":
    main()
