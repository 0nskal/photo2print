"""Rough strength estimate: linear elasticity on a voxel grid.

The piece is cut into small cubes, held at its base or its back and loaded at
one spot. It assumes solid plastic and small deflections, so it is a hint
where a part is weak, not a certificate.
"""

from __future__ import annotations

import base64

import numpy as np
from PIL import Image, ImageDraw
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import cg

from .mesh import turn_matrix
from .sandbox import Build

# Young's modulus and tensile strength in MPa, typical data sheet values
MATERIALS = {"pla": (3000, 50), "petg": (2000, 45), "abs": (2100, 38)}
PRINTED = 0.5  # printed layers hold about half of what solid plastic does
NU = 0.35
CELLS = 9_000
G = 9.81


class StressError(ValueError):
    pass


def _voxels(v: np.ndarray, f: np.ndarray, pitch: float) -> np.ndarray:
    from manifold3d import Manifold, Mesh

    mesh = Mesh(v.astype(np.float32), f)
    mesh.merge()
    solid = Manifold(mesh)
    lo = v.min(0)
    n = np.maximum(1, np.ceil((v.max(0) - lo) / pitch - 1e-6).astype(int))
    grid = np.zeros(tuple(n), bool)
    fine = 3  # draw finer, then take the majority
    for k in range(n[2]):
        img = Image.new("1", (int(n[0]) * fine, int(n[1]) * fine))
        draw = ImageDraw.Draw(img)
        rings = []
        for p in solid.slice(float(lo[2] + (k + 0.5) * pitch)).to_polygons():
            q = (np.asarray(p, float) - lo[:2]) / pitch * fine - 0.5
            area = 0.5 * float(np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]))
            rings.append((area, q))
        for area, q in sorted(rings, key=lambda r: -abs(r[0])):  # holes after the outline around them
            draw.polygon([tuple(c) for c in q.tolist()], fill=1 if area > 0 else 0)
        a = np.asarray(img, dtype=np.uint8).T.reshape(n[0], fine, n[1], fine)
        grid[:, :, k] = a.sum((1, 3)) >= fine * fine * 0.45
    return grid


CORNERS = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]])


def _element(e: float, h: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Stiffness of one cube, strain matrix at its centre, material matrix."""
    s = CORNERS * 2 - 1
    lam, mu = e * NU / ((1 + NU) * (1 - 2 * NU)), e / (2 * (1 + NU))
    d = np.diag([2 * mu] * 3 + [mu] * 3).astype(float)
    d[:3, :3] += lam

    def b_at(p):
        q = 1 + s * p
        g = np.column_stack([s[:, 0] * q[:, 1] * q[:, 2], s[:, 1] * q[:, 0] * q[:, 2], s[:, 2] * q[:, 0] * q[:, 1]]) / 8 * (2 / h)
        b = np.zeros((6, 24))
        for i, (x, y, z) in enumerate(g):
            b[:, 3 * i : 3 * i + 3] = [[x, 0, 0], [0, y, 0], [0, 0, z], [y, x, 0], [0, z, y], [z, 0, x]]
        return b

    k = np.zeros((24, 24))
    for p in np.array(np.meshgrid(*[[-1, 1]] * 3)).reshape(3, -1).T / np.sqrt(3):
        b = b_at(p)
        k += b.T @ d @ b * (h / 2) ** 3
    return k, b_at(np.zeros(3)), d


def _pack(a: np.ndarray, kind) -> str:
    return base64.b64encode(np.ascontiguousarray(a, kind).tobytes()).decode()


def analyse(build: Build, piece: str, at, direction, kg: float, held: str, material: str) -> dict:
    names = [p["name"] for p in build.report["pieces"]]
    if piece not in names:
        raise StressError("unknown_piece")
    k = names.index(piece)
    info, data = build.report["pieces"][k], build.arrays()
    v = (data[f"s{k}_v"].astype(float) - info["move"]) @ turn_matrix(info["turn"])  # back to how it stands assembled
    f = data[f"s{k}_f"]
    h = max((info["volume_cm3"] * 1000 / CELLS) ** (1 / 3), float(np.ptp(v, axis=0).max()) / 220)
    lo = v.min(0)
    grid = _voxels(v, f, h)
    cells = np.argwhere(grid)
    if len(cells) < 8:
        raise StressError("too_thin")

    # number the grid points that belong to a cube
    shape = np.array(grid.shape) + 1
    corner = cells[:, None, :] + CORNERS[None]
    flat = corner[..., 0] * shape[1] * shape[2] + corner[..., 1] * shape[2] + corner[..., 2]
    used, nodes = np.unique(flat, return_inverse=True)
    nodes = nodes.reshape(flat.shape)
    pos = np.column_stack(np.unravel_index(used, shape)) * h + lo

    e, strength = MATERIALS[material]
    ke, b0, d = _element(e, h)
    dof = (nodes[:, :, None] * 3 + np.arange(3)).reshape(len(cells), 24)
    stiff = coo_matrix(
        (np.tile(ke.ravel(), len(cells)), (np.repeat(dof, 24, 1).ravel(), np.tile(dof, (1, 24)).ravel())), shape=(3 * len(used),) * 2
    ).tocsr()

    fixed = pos[:, 2] < lo[2] + h * 0.6 if held == "base" else pos[:, 1] > pos[:, 1].max() - h * 0.6
    at = np.asarray(at, float)
    dist = np.linalg.norm(pos - at, axis=1)
    loaded = dist < max(2.5 * h, dist.min() + h)
    loaded &= ~fixed
    if not loaded.any():
        raise StressError("load_on_support")
    force = np.zeros((len(used), 3))
    way = np.asarray(direction, float)
    force[loaded] = way / (np.linalg.norm(way) or 1) * kg * G / loaded.sum()

    free = np.flatnonzero(np.repeat(~fixed, 3))
    kff, rhs = stiff[free][:, free], force.ravel()[free]
    diag = kff.diagonal()
    x, info_cg = cg(kff, rhs, rtol=1e-3, maxiter=4000, M=diags(1 / diag))
    if info_cg != 0 or not np.isfinite(x).all():
        raise StressError("not_solved")
    u = np.zeros(3 * len(used))
    u[free] = x

    s = u[dof] @ (d @ b0).T
    mises = np.sqrt(0.5 * ((s[:, 0] - s[:, 1]) ** 2 + (s[:, 1] - s[:, 2]) ** 2 + (s[:, 2] - s[:, 0]) ** 2) + 3 * (s[:, 3:] ** 2).sum(1))
    peak = float(np.quantile(mises, 0.997))  # single cubes at sharp corners mean nothing
    limit = strength * PRINTED

    from manifold3d import Manifold, Mesh
    from scipy.spatial import cKDTree

    # big flat faces need points in the middle, or the colours smear across them
    fine = Manifold(Mesh(v.astype(np.float32), f)).refine_to_length(float(np.ptp(v, axis=0).max()) / 45).to_mesh()
    v, f = np.asarray(fine.vert_properties)[:, :3].astype(float), np.asarray(fine.tri_verts)

    near, idx = cKDTree(cells * h + lo + h / 2).query(v, k=4)
    w = 1 / np.maximum(near, h * 0.1)
    ratio = (mises[idx] * w).sum(1) / w.sum(1) / limit
    bend = u.reshape(-1, 3)[cKDTree(pos).query(v)[1]]
    sag = float(np.linalg.norm(u.reshape(-1, 3), axis=1).max())
    worst = cells[int(np.argmin(np.abs(mises - peak)))] * h + lo + h / 2
    return {
        "piece": piece, "stress_mpa": round(peak, 2), "limit_mpa": limit, "safety": round(min(limit / max(peak, 1e-6), 999), 2),
        "sag_mm": round(sag, 3), "holds_kg": round(kg * limit / max(peak, 1e-6), 1), "weak_spot": worst.round(1).tolist(),
        "v": _pack(v, "<f4"), "f": _pack(f, "<u4"), "ratio": _pack(np.clip(ratio, 0, 4), "<f4"), "bend": _pack(bend, "<f4"),
    }  # fmt: skip
