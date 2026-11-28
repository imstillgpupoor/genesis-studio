"""S3 build latency, S4 post-build setters, S5 per-frame host transfer cost.

Run twice per backend: the first run is cold (empty kernel cache), the second warm.
    python spikes/s3_s4_s5_runtime.py --backend cpu|gpu --scenario franka|batched|mpm
"""

import argparse
import json
import time

import numpy as np
import torch

import genesis as gs


def sync():
    if torch.backends.mps.is_available():
        torch.mps.synchronize()
    if torch.cuda.is_available():
        torch.cuda.synchronize()


def make_scene(scenario, n_envs):
    sim = gs.options.SimOptions(dt=0.01)
    kwargs = dict(sim_options=sim, show_viewer=False)
    if scenario == "mpm":
        kwargs["mpm_options"] = gs.options.MPMOptions(lower_bound=(-0.5, -0.5, 0.0), upper_bound=(0.5, 0.5, 1.0))
    scene = gs.Scene(**kwargs)
    scene.add_entity(gs.morphs.Plane())
    franka = scene.add_entity(gs.morphs.MJCF(file="xml/franka_emika_panda/panda.xml"))
    cubes = []
    if scenario in ("franka", "batched"):
        for i in range(10):
            cubes.append(
                scene.add_entity(gs.morphs.Box(size=(0.04, 0.04, 0.04), pos=(0.5 + 0.06 * (i % 5), -0.15 + 0.08 * (i // 5), 0.02)))
            )
    sand = None
    if scenario == "mpm":
        sand = scene.add_entity(
            material=gs.materials.MPM.Sand(),
            morph=gs.morphs.Box(pos=(0.3, 0.0, 0.15), size=(0.15, 0.15, 0.15)),
        )
    t0 = time.perf_counter()
    scene.build(n_envs=n_envs)
    build_s = time.perf_counter() - t0
    return scene, franka, cubes, sand, build_s


def timeit(fn, n=50):
    fn()
    sync()
    t0 = time.perf_counter()
    for _ in range(n):
        fn()
    sync()
    return (time.perf_counter() - t0) / n * 1e3  # ms


def try_setter(name, fn, check=None):
    try:
        t0 = time.perf_counter()
        fn()
        sync()
        ms = (time.perf_counter() - t0) * 1e3
        ok = True if check is None else bool(check())
        return {"setter": name, "ok": ok, "ms": round(ms, 2)}
    except Exception as e:  # noqa: BLE001
        return {"setter": name, "ok": False, "error": f"{type(e).__name__}: {str(e).splitlines()[0][:120]}"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="cpu")
    ap.add_argument("--scenario", default="franka")
    ap.add_argument("--envs", type=int, default=None)
    args = ap.parse_args()

    t0 = time.perf_counter()
    gs.init(backend=getattr(gs, args.backend), logging_level="warning")
    init_s = time.perf_counter() - t0

    n_envs = args.envs if args.envs is not None else (4096 if args.scenario == "batched" else 0)
    scene, franka, cubes, sand, build_s = make_scene(args.scenario, n_envs)
    out = {"backend": args.backend, "scenario": args.scenario, "n_envs": n_envs,
           "init_s": round(init_s, 2), "build_s": round(build_s, 2)}

    step_ms = timeit(scene.step, n=30)
    out["step_ms"] = round(step_ms, 3)

    # S5: per-frame transfer of every rigid link pose to host numpy
    solver = scene.sim.rigid_solver

    def pull_links():
        pos = solver.get_links_pos()
        quat = solver.get_links_quat()
        return pos.cpu().numpy(), quat.cpu().numpy()

    p, q = pull_links()
    out["n_links"] = int(solver.n_links)
    out["links_pose_shape"] = list(p.shape)
    out["pull_links_ms"] = round(timeit(pull_links), 3)
    packed = np.concatenate([p.reshape(-1, 3), q.reshape(-1, 4)], axis=1).astype(np.float32)
    out["links_frame_bytes"] = int(packed.nbytes)

    if sand is not None:
        def pull_particles():
            return sand.get_particles_pos().cpu().numpy()
        pp = pull_particles()
        out["n_particles"] = int(pp.reshape(-1, 3).shape[0])
        out["pull_particles_ms"] = round(timeit(pull_particles), 3)
        out["particles_frame_bytes_f32"] = int(pp.astype(np.float32).nbytes)
        out["particles_frame_bytes_f16"] = int(pp.astype(np.float16).nbytes)

    # S4: which properties change after build (single-env scenarios only to keep it simple)
    if n_envs == 0:
        n_dofs = franka.n_dofs
        cube = cubes[0] if cubes else None
        results = [
            try_setter("entity.set_pos", lambda: franka.set_pos((0.0, 0.1, 0.0)),
                       lambda: torch.allclose(franka.get_pos().cpu(), torch.tensor([0.0, 0.1, 0.0]), atol=1e-5)),
            try_setter("entity.set_quat", lambda: franka.set_quat((1.0, 0.0, 0.0, 0.0))),
            try_setter("entity.set_dofs_position", lambda: franka.set_dofs_position(np.zeros(n_dofs))),
            try_setter("entity.set_dofs_kp", lambda: franka.set_dofs_kp(np.full(n_dofs, 500.0)),
                       lambda: float(franka.get_dofs_kp()[0]) == 500.0),
            try_setter("entity.set_dofs_kv", lambda: franka.set_dofs_kv(np.full(n_dofs, 50.0))),
            try_setter("entity.set_dofs_limit", lambda: franka.set_dofs_limit(np.full(n_dofs, -1.0), np.full(n_dofs, 1.0))),
            try_setter("entity.set_dofs_damping", lambda: franka.set_dofs_damping(np.full(n_dofs, 1.0))),
            try_setter("entity.set_dofs_armature", lambda: franka.set_dofs_armature(np.full(n_dofs, 0.1))),
            try_setter("entity.set_dofs_force_range", lambda: franka.set_dofs_force_range(np.full(n_dofs, -50.0), np.full(n_dofs, 50.0))),
            try_setter("entity.set_friction", lambda: franka.set_friction(0.8)),
            try_setter("entity.set_links_mass", lambda: franka.set_links_mass(np.full(franka.n_links, 1.0))),
            try_setter("entity.set_links_COM", lambda: franka.set_links_COM(np.zeros((franka.n_links, 3)))),
            try_setter("solver.set_global_sol_params", lambda: solver.set_global_sol_params(np.array([0.02, 1.0, 0.9, 0.95, 0.001, 0.5, 2.0]))),
        ]
        if cube is not None:
            results.append(try_setter("cube.set_pos", lambda: cube.set_pos((0.6, 0.0, 0.3))))
            results.append(try_setter("cube.set_mass", lambda: cube.set_mass(0.5)))
        # gravity: look for a runtime setter
        has_gravity_setter = [n for n in dir(scene.sim) if "gravity" in n.lower()] + [n for n in dir(solver) if "gravity" in n.lower()]
        results.append({"setter": "gravity (attrs found)", "ok": bool(has_gravity_setter), "attrs": has_gravity_setter})
        try:
            scene.step()
            results.append({"setter": "step after setters", "ok": True})
        except Exception as e:  # noqa: BLE001
            results.append({"setter": "step after setters", "ok": False, "error": str(e)[:120]})
        out["setters"] = results

    print("RESULT " + json.dumps(out))


if __name__ == "__main__":
    main()
