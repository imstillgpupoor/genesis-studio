"""Extract per-link visual meshes (in link-local coordinates) and per-frame link poses from a built scene."""

from __future__ import annotations

import hashlib
import struct
from typing import Any

import numpy as np

POSE_FRAME = 2  # binary message tag for pose frames


def quat_rotate(q_wxyz: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Rotate row vectors ``v`` (N, 3) by unit quaternion ``q`` (w, x, y, z)."""
    w, xyz = float(q_wxyz[0]), np.asarray(q_wxyz[1:], dtype=np.float64)
    t = 2.0 * np.cross(xyz, v)
    return v + w * t + np.cross(xyz, t)


class _MeshTable:
    """Unique meshes, quantized: uint16 positions inside each mesh's AABB, uint16 indices when they fit.

    Identical meshes (the same cube or robot link used many times) are stored once.
    """

    def __init__(self):
        self.meshes: list[dict[str, Any]] = []
        self.chunks: list[bytes] = []
        self.size = 0
        self._by_digest: dict[bytes, int] = {}

    def _append(self, data: bytes) -> int:
        offset = self.size
        pad = (-len(data)) % 4  # keep typed-array views aligned
        self.chunks.append(data + b"\0" * pad)
        self.size += len(data) + pad
        return offset

    def add(self, verts: np.ndarray, faces: np.ndarray) -> int:
        digest = hashlib.blake2b(verts.astype(np.float32).tobytes() + faces.tobytes(), digest_size=16).digest()
        if digest in self._by_digest:
            return self._by_digest[digest]
        lo = verts.min(axis=0) if len(verts) else np.zeros(3)
        hi = verts.max(axis=0) if len(verts) else np.zeros(3)
        extent = np.where(hi - lo > 1e-12, hi - lo, 1.0)
        q = np.round((verts - lo) / extent * 65535.0).astype(np.uint16)
        index_type = 16 if len(verts) <= 65535 else 32
        idx = faces.astype(np.uint16 if index_type == 16 else np.uint32)
        mesh = {
            "vCount": len(verts),
            "iCount": len(faces),
            "min": [float(v) for v in lo],
            "extent": [float(v) for v in extent],
            "positions": self._append(q.tobytes()),
            "indices": self._append(idx.tobytes()),
            "indexType": index_type,
        }
        self.meshes.append(mesh)
        self._by_digest[digest] = len(self.meshes) - 1
        return len(self.meshes) - 1

    def blob(self) -> bytes:
        return b"".join(self.chunks)


def extract(scene, nodes_by_name: dict[str, tuple[str, str]], generation: int) -> tuple[dict[str, Any], bytes]:
    """Header (JSON-able) and the binary mesh blob it indexes (served at ``header["url"]``).

    ``nodes_by_name`` maps entity name -> (stage node id, morph type key). Each link lists the meshes it shows, in
    link-local coordinates: ``{"mesh": index into header["meshes"], "color": [r, g, b] | None}``.
    """
    table = _MeshTable()
    links = []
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
                    "mesh": table.add(local, faces),
                    "color": [float(c) for c in color[:3]] if color is not None else None,
                })
            links.append({
                "idx": int(link.idx),
                "name": link.name,
                "entity": entity.name,
                "nodeId": nodes_by_name.get(entity.name, (None, None))[0],
                "morph": nodes_by_name.get(entity.name, (None, None))[1],
                "isBase": int(link.idx) == base_idx,
                "meshes": meshes,
            })
    blob = table.blob()
    header = {
        "type": "geometry",
        "generation": generation,
        "nLinks": len(links),
        "links": links,
        "meshes": table.meshes,
        "bytes": len(blob),
        "url": f"/geometry/{generation}.bin",
    }
    return header, blob


def decode_positions(header: dict[str, Any], blob: bytes, mesh_index: int) -> np.ndarray:
    """Inverse of the quantization, for tests and tools."""
    m = header["meshes"][mesh_index]
    q = np.frombuffer(blob, dtype=np.uint16, count=m["vCount"] * 3, offset=m["positions"]).reshape(-1, 3)
    return np.asarray(m["min"]) + q.astype(np.float64) / 65535.0 * np.asarray(m["extent"])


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
