"""P0 throwaway prototype: Genesis scene -> WebSocket -> three.js viewport.

Proves the client-rendered viewport path from PLAN.md §4.4:
  * visual meshes are sent once, expressed in each link's frame
  * every frame only link poses are streamed (float32 pos + wxyz quat)
  * UI actions are commands that echo the equivalent Genesis Python

    .venv/bin/python spikes/proto/server.py [--backend cpu|gpu] [--port 8765]
"""

import argparse
import asyncio
import json
import pathlib
import struct
import time

import numpy as np
from aiohttp import WSMsgType, web
from scipy.spatial.transform import Rotation as R

import genesis as gs

HERE = pathlib.Path(__file__).parent
FRANKA_HOME = [0.0, -0.4, 0.0, -2.2, 0.0, 1.9, 0.8, 0.04, 0.04]


def wxyz_to_rot(q):
    return R.from_quat([q[1], q[2], q[3], q[0]])


class Session:
    def __init__(self, backend):
        gs.init(backend=getattr(gs, backend), logging_level="warning")
        self.scene = gs.Scene(sim_options=gs.options.SimOptions(dt=0.01), show_viewer=False)
        self.scene.add_entity(gs.morphs.Plane(), name="ground")
        self.franka = self.scene.add_entity(gs.morphs.MJCF(file="xml/franka_emika_panda/panda.xml"), name="franka")
        for i in range(6):
            self.scene.add_entity(
                gs.morphs.Box(size=(0.05, 0.05, 0.05), pos=(0.45 + 0.07 * (i % 3), -0.1 + 0.2 * (i // 3), 0.025)),
                name=f"cube_{i}",
            )
        t0 = time.perf_counter()
        self.scene.build()
        self.build_s = time.perf_counter() - t0
        self.solver = self.scene.sim.rigid_solver
        self.targets = np.array(FRANKA_HOME, dtype=np.float64)
        self.franka.set_dofs_position(self.targets)
        self.franka.control_dofs_position(self.targets)
        self.playing = True
        self.step_count = 0
        self.header, self.blob = self._pack_geometry()

    def _pack_geometry(self):
        """Merge each link's visual geoms into one mesh in link-local coordinates."""
        verts, idxs, links = [], [], []
        v_off = i_off = 0
        for entity in self.scene.entities:
            for link in entity.links:
                meshes = []
                for vg in link.vgeoms:
                    local = wxyz_to_rot(vg.init_quat).apply(vg.init_vverts) + vg.init_pos
                    faces = np.asarray(vg.init_vfaces, dtype=np.uint32).reshape(-1)
                    color = getattr(vg.surface, "color", None)
                    meshes.append({
                        "vOffset": v_off, "vCount": int(local.shape[0]),
                        "iOffset": i_off, "iCount": int(faces.shape[0]),
                        "color": list(color[:3]) if color is not None else None,
                    })
                    verts.append(local.astype(np.float32).reshape(-1))
                    idxs.append(faces)
                    v_off += local.shape[0]
                    i_off += faces.shape[0]
                links.append({"idx": int(link.idx), "name": link.name, "entity": entity.name, "meshes": meshes})
        vb = np.concatenate(verts).astype(np.float32).tobytes()
        ib = np.concatenate(idxs).astype(np.uint32).tobytes()
        header = {
            "type": "scene",
            "nLinks": int(self.solver.n_links),
            "links": links,
            "vertexBytes": len(vb),
            "indexBytes": len(ib),
            "dofNames": [j.name for j in self.franka.joints if j.n_dofs > 0],
            "dofLimits": self.franka.get_dofs_limit()[0].cpu().numpy().tolist(),
            "dofLimitsUpper": self.franka.get_dofs_limit()[1].cpu().numpy().tolist(),
            "targets": self.targets.tolist(),
            "buildSeconds": round(self.build_s, 2),
        }
        return header, vb + ib

    def pose_frame(self):
        pos = self.solver.get_links_pos().cpu().numpy().reshape(-1, 3)
        quat = self.solver.get_links_quat().cpu().numpy().reshape(-1, 4)
        poses = np.concatenate([pos, quat], axis=1).astype(np.float32)
        return struct.pack("<If", self.step_count, self.step_count * self.scene.dt) + poses.tobytes()

    # --- commands: each returns the Python a user would write for the same edit ---
    def cmd(self, msg):
        c = msg.get("cmd")
        if c == "play":
            self.playing = True
            return "# play"
        if c == "pause":
            self.playing = False
            return "# pause"
        if c == "step":
            self.scene.step()
            self.step_count += 1
            return "scene.step()"
        if c == "reset":
            self.scene.reset()
            self.targets = np.array(FRANKA_HOME, dtype=np.float64)
            self.franka.set_dofs_position(self.targets)
            self.franka.control_dofs_position(self.targets)
            return "scene.reset()"
        if c == "set_dof":
            i, v = int(msg["i"]), float(msg["value"])
            self.targets[i] = v
            self.franka.control_dofs_position(self.targets)
            if not self.playing:
                self.franka.set_dofs_position(self.targets)
            return f"franka.control_dofs_position({np.round(self.targets, 3).tolist()})"
        return f"# unknown command {c!r}"


async def sim_loop(app):
    session: Session = app["session"]
    clients: set = app["clients"]
    dt = session.scene.dt
    next_t = time.perf_counter()
    stat_t, stat_frames, stat_bytes = time.perf_counter(), 0, 0
    tick = 0
    while True:
        tick += 1
        if session.playing:
            session.scene.step()
            session.step_count += 1
        if clients and tick % 2 == 0:  # 50 Hz broadcast at dt=0.01
            frame = session.pose_frame()
            stat_frames += 1
            stat_bytes += len(frame)
            await asyncio.gather(*(ws.send_bytes(frame) for ws in list(clients)), return_exceptions=True)
        now = time.perf_counter()
        if now - stat_t > 2.0:
            stats = {"type": "stats", "fps": round(stat_frames / (now - stat_t), 1),
                     "kbps": round(stat_bytes * 8 / 1000 / (now - stat_t), 1), "frameBytes": len(session.pose_frame())}
            await asyncio.gather(*(ws.send_str(json.dumps(stats)) for ws in list(clients)), return_exceptions=True)
            stat_t, stat_frames, stat_bytes = now, 0, 0
        next_t += dt
        await asyncio.sleep(max(0.0, next_t - time.perf_counter()))


async def ws_handler(request):
    app = request.app
    session: Session = app["session"]
    ws = web.WebSocketResponse(max_msg_size=0)
    await ws.prepare(request)
    await ws.send_str(json.dumps(session.header))
    await ws.send_bytes(session.blob)
    app["clients"].add(ws)
    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                python = session.cmd(json.loads(msg.data))
                await ws.send_str(json.dumps({"type": "log", "python": python, "playing": session.playing}))
    finally:
        app["clients"].discard(ws)
    return ws


async def index(_request):
    return web.FileResponse(HERE / "index.html")


async def on_startup(app):
    def report(task):
        if not task.cancelled() and task.exception() is not None:
            import traceback

            traceback.print_exception(task.exception())

    app["task"] = asyncio.create_task(sim_loop(app))
    app["task"].add_done_callback(report)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="cpu")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    app = web.Application()
    app["session"] = Session(args.backend)
    app["clients"] = set()
    app.router.add_get("/", index)
    app.router.add_get("/ws", ws_handler)
    app.on_startup.append(on_startup)
    print(f"build took {app['session'].build_s:.2f}s; serving http://localhost:{args.port}", flush=True)
    web.run_app(app, host="127.0.0.1", port=args.port, print=None)


if __name__ == "__main__":
    main()
