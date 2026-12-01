"""Engine-independent mesh post-processing and export.

Input: the engine's raw mesh, Y-up, roughly in [-1, 1].
Output files:
  * ``model.glb``  Y-up (glTF convention), base on y = 0, centred in X/Z.
  * ``model.stl``, ``model.obj``  Z-up (slicer convention), base on z = 0,
    centred in X/Y, so it lands flat on the build plate.
Units are millimetres when ``target_mm`` > 0, model units otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import trimesh

Y_UP_TO_Z_UP = trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0])


@dataclass
class MeshStats:
    faces: int
    raw_faces: int
    watertight: bool
    dims: list[float]  # [x, y, z] in print orientation (Z up)
    dims_unit: str  # "mm" | "model"


# Quadric decimation occasionally leaves one non-manifold edge. The result depends on
# the target and the aggressiveness, so retry with small variations until it is watertight.
_DECIMATION_TRIES = [(1.0, None), (1.0, 5), (1.0, 3), (0.97, 5), (1.04, 5), (0.94, 3), (1.08, 3), (1.0, 1)]


def _decimate(mesh: trimesh.Trimesh, max_faces: int) -> trimesh.Trimesh:
    if max_faces <= 0 or len(mesh.faces) <= max_faces:
        return mesh
    for scale, aggression in _DECIMATION_TRIES:
        target = min(len(mesh.faces) - 1, int(max_faces * scale))
        try:
            reduced = mesh.simplify_quadric_decimation(face_count=target, aggression=aggression)
        except Exception:
            continue
        reduced.merge_vertices()
        reduced.remove_unreferenced_vertices()
        if not reduced.is_watertight:
            trimesh.repair.fill_holes(reduced)
        if reduced.is_watertight or not mesh.is_watertight:
            return reduced
    # never trade a watertight mesh for a leaky one: keep the full-size mesh
    return mesh


def postprocess(raw: trimesh.Trimesh, max_faces: int, target_mm: float, out_dir: Path, report=None) -> MeshStats:
    def step(p: float, msg: str) -> None:
        if report:
            report(p, msg)

    raw_faces = int(len(raw.faces))
    mesh = raw.copy()
    if not mesh.is_watertight:
        trimesh.repair.fill_holes(mesh)
    trimesh.repair.fix_normals(mesh)

    step(0.05, "Reducing triangles")
    mesh = _decimate(mesh, max_faces)

    step(0.6, "Scaling")
    if target_mm and target_mm > 0:
        mesh.apply_scale(float(target_mm) / float(mesh.extents.max()))

    # Y-up: base on y = 0, centred in X/Z
    lo, hi = mesh.bounds
    mesh.apply_translation([-(lo[0] + hi[0]) / 2, -lo[1], -(lo[2] + hi[2]) / 2])

    out_dir.mkdir(parents=True, exist_ok=True)
    step(0.7, "Exporting GLB")
    mesh.export(out_dir / "model.glb")

    printable = mesh.copy()
    printable.apply_transform(Y_UP_TO_Z_UP)
    lo, hi = printable.bounds
    printable.apply_translation([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    step(0.8, "Exporting STL")
    printable.export(out_dir / "model.stl")
    step(0.9, "Exporting OBJ")
    printable.export(out_dir / "model.obj", include_normals=False)
    step(1.0, "Done")

    return MeshStats(
        faces=int(len(mesh.faces)),
        raw_faces=raw_faces,
        watertight=bool(mesh.is_watertight),
        dims=[round(float(v), 2) for v in printable.extents],
        dims_unit="mm" if target_mm and target_mm > 0 else "model",
    )
