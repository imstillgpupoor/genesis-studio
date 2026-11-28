"""Extract per-link visual meshes (in link-local coordinates) and per-frame link poses from a built scene."""

from __future__ import annotations

import struct
from typing import Any

import numpy as np

POSE_FRAME = 2  # binary message tag for pose frames
GEOMETRY_FRAME = 1  # binary message tag for geometry blobs


def quat_rotate(q_wxyz: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Rotate row vectors ``v`` (N, 3) by unit quaternion ``q`` (w, x, y, z)."""
    w, xyz = float(q_wxyz[0]), np.asarray(q_wxyz[1:], dtype=np.float64)
    t = 2.0 * np.cross(xyz, v)
    return v + w * t + np.cross(xyz, t)


def extract(scene, nodes_by_name: dict[str, tuple[str, str]], generation: int) -> tuple[dict[str, Any], bytes]:
    """Header (JSON-able) and blob ``[tag, generation, float32 vertices..., uint32 indices...]``.

    ``nodes_by_name`` maps entity name -> (stage node id, morph type key).
    """
    verts, idxs, links = [], [], []
    v_off = i_off = 0
    for entity in scene.entities:
        base_idx = int(entity.base_link.idx)
        for link in entity.links:
            meshes = []
            for vg in link.vgeoms:
                local = quat_rotate(np.asarray(vg.init_quat), np.asarray(vg.init_vverts, dtype=np.float64))
                local = local + np.asarray(vg.init_pos, dtype=np.float64)
                faces = np.asarray(vg.init_vfaces, dtype=np.uint32).reshape(-1)
                color = getattr(vg.surface, "color", None)
                meshes.append({
                    "vOffset": v_off, "vCount": int(local.shape[0]),
                    "iOffset": i_off, "iCount": int(faces.shape[0]),
                    "color": [float(c) for c in color[:3]] if color is not None else None,
                })
                verts.append(local.astype(np.float32).reshape(-1))
                idxs.append(faces)
                v_off += local.shape[0]
                i_off += faces.shape[0]
            links.append({
                "idx": int(link.idx),
                "name": link.name,
                "entity": entity.name,
                "nodeId": nodes_by_name.get(entity.name, (None, None))[0],
                "morph": nodes_by_name.get(entity.name, (None, None))[1],
                "isBase": int(link.idx) == base_idx,
                "meshes": meshes,
            })
    vb = (np.concatenate(verts) if verts else np.zeros(0, np.float32)).astype(np.float32).tobytes()
    ib = (np.concatenate(idxs) if idxs else np.zeros(0, np.uint32)).astype(np.uint32).tobytes()
    header = {
        "type": "geometry",
        "generation": generation,
        "nLinks": len(links),
        "links": links,
        "vertexBytes": len(vb),
        "indexBytes": len(ib),
    }
    return header, struct.pack("<II", GEOMETRY_FRAME, generation) + vb + ib


def pose_frame(scene, generation: int, step: int) -> bytes:
    """``[tag u32, generation u32, step u32, t f32]`` + n_links * (pos xyz, quat wxyz) float32."""
    solver = scene.sim.rigid_solver
    if not solver.is_active or solver.n_links == 0:
        poses = np.zeros((0, 7), np.float32)
    else:
        pos = solver.get_links_pos().cpu().numpy().reshape(-1, 3)
        quat = solver.get_links_quat().cpu().numpy().reshape(-1, 4)
        poses = np.concatenate([pos, quat], axis=1).astype(np.float32)
    return struct.pack("<IIIf", POSE_FRAME, generation, step, step * scene.dt) + poses.tobytes()
