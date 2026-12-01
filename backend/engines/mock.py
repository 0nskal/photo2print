"""Mock engine: no GPU, no weights, realistic pacing.

It ignores the photos and builds a small robot figurine from a signed distance
field, evaluated chunk by chunk (so the ``decoding`` stage is real work, like
Hunyuan's volume decoding) and meshed with marching cubes. The seed changes the
pose and proportions, so "same seed = same model" holds here too.

Total time is about ``P2P_MOCK_SECONDS`` (default 15) at 50 steps.
"""

from __future__ import annotations

import os
import time

import numpy as np
from PIL import Image

from .base import Cancelled, EngineResult, Job, Settings

# Grid actually sampled for each octree_resolution. Lower than the real thing to
# keep the mock fast on a laptop, still enough triangles to make decimation matter.
GRID = {256: 192, 384: 256, 512: 320}


def _total_seconds() -> float:
    try:
        return max(0.5, float(os.environ.get("P2P_MOCK_SECONDS", "15")))
    except ValueError:
        return 15.0


class MockEngine:
    name = "mock"

    def __init__(self) -> None:
        self._loaded: set[str] = set()

    # -- interface ---------------------------------------------------------
    def health(self) -> dict:
        return {
            "ready": True,
            "gpu": None,
            "models": {"single": "installed", "multi": "installed"},
            "detail": None,
        }

    def will_load_model(self, settings: Settings) -> bool:
        return settings.mode not in self._loaded

    def estimate(self, settings: Settings) -> dict[str, float]:
        t = _total_seconds()
        return {
            "background": 0.05 * t,
            "loading_model": 0.15 * t,
            "diffusion": 0.55 * t * settings.steps / 50,
            "decoding": 0.25 * t,
            "postprocess": 0.05 * t,
        }

    def run(self, job: Job, images: dict[str, Image.Image], settings: Settings, report, cancelled) -> EngineResult:
        est = self.estimate(settings)

        def wait(seconds: float) -> None:
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                if cancelled():
                    raise Cancelled()
                time.sleep(min(0.05, max(0.0, end - time.monotonic())))

        if settings.remove_bg:
            views = list(images)
            for i, view in enumerate(views):
                report("background", i / len(views), f"Removing background: {view}", {"view": view})
                wait(est["background"] / len(views))
            report("background", 1.0, "Background removed")

        if self.will_load_model(settings):
            for i in range(10):
                report("loading_model", i / 10, "Loading model weights")
                wait(est["loading_model"] / 10)
            self._loaded.add(settings.mode)
            report("loading_model", 1.0, "Model loaded")

        per_step = est["diffusion"] / settings.steps
        for step in range(settings.steps):
            report("diffusion", step / settings.steps, f"Step {step}/{settings.steps}", {"step": step, "total": settings.steps})
            wait(per_step)
        report("diffusion", 1.0, f"Step {settings.steps}/{settings.steps}", {"step": settings.steps, "total": settings.steps})

        mesh = self._decode(job.seed, GRID.get(settings.octree_resolution, 192), est["decoding"], report, cancelled)
        return EngineResult(mesh=mesh)

    # -- figurine ------------------------------------------------------------
    def _decode(self, seed: int, n: int, budget: float, report, cancelled):
        import trimesh
        from skimage.measure import marching_cubes

        rng = np.random.default_rng(seed)
        p = {
            "head": rng.uniform(0.9, 1.1),
            "antenna": rng.uniform(0.16, 0.3),
            "arm_l": rng.uniform(-0.35, 0.45),
            "arm_r": rng.uniform(-0.35, 0.1),
            "belly": rng.uniform(0.0, 1.0) > 0.5,
            "lean": rng.uniform(-0.06, 0.06),
        }

        lim = 1.05
        axis = np.linspace(-lim, lim, n, dtype=np.float32)
        vol = np.empty((n, n, n), dtype=np.float32)
        chunks = 64
        bounds = np.linspace(0, n, chunks + 1).astype(int)
        start = time.monotonic()
        for i in range(chunks):
            if cancelled():
                raise Cancelled()
            a, b = bounds[i], bounds[i + 1]
            x, y, z = np.meshgrid(axis[a:b], axis, axis, indexing="ij")
            vol[a:b] = _robot_sdf(x, y, z, p)
            report("decoding", (i + 1) / chunks, f"Decoding volume {i + 1}/{chunks}", {"chunk": i + 1, "total": chunks})
            # pace the mock so the stage takes roughly its share of the budget
            ahead = budget * 0.85 * (i + 1) / chunks - (time.monotonic() - start)
            if ahead > 0:
                time.sleep(ahead)

        # close the surface at the grid border so the mesh is always watertight
        vol[0, :, :] = vol[-1, :, :] = vol[:, 0, :] = vol[:, -1, :] = vol[:, :, 0] = vol[:, :, -1] = 1.0
        verts, faces, _normals, _ = marching_cubes(vol, level=0.0, spacing=(axis[1] - axis[0],) * 3)
        verts -= lim
        mesh = trimesh.Trimesh(vertices=verts, faces=faces[:, ::-1], process=True)
        # keep the biggest shell only, like Hunyuan's floater remover
        parts = mesh.split(only_watertight=False)
        if len(parts) > 1:
            mesh = max(parts, key=lambda m: len(m.faces))
        return mesh


# -- signed distance helpers (all vectorised numpy) -----------------------------

def _smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b + (a - b) * h - k * h * (1.0 - h)


def _smax(a, b, k):
    return -_smin(-a, -b, k)


def _round_box(x, y, z, c, half, r):
    qx = np.abs(x - c[0]) - (half[0] - r)
    qy = np.abs(y - c[1]) - (half[1] - r)
    qz = np.abs(z - c[2]) - (half[2] - r)
    outside = np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2 + np.maximum(qz, 0) ** 2)
    inside = np.minimum(np.maximum(qx, np.maximum(qy, qz)), 0)
    return outside + inside - r


def _sphere(x, y, z, c, r):
    return np.sqrt((x - c[0]) ** 2 + (y - c[1]) ** 2 + (z - c[2]) ** 2) - r


def _capsule(x, y, z, a, b, r):
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)
    ba = b - a
    px, py, pz = x - a[0], y - a[1], z - a[2]
    h = np.clip((px * ba[0] + py * ba[1] + pz * ba[2]) / float(ba @ ba), 0.0, 1.0)
    dx, dy, dz = px - ba[0] * h, py - ba[1] * h, pz - ba[2] * h
    return np.sqrt(dx * dx + dy * dy + dz * dz) - r


def _cylinder(x, y, z, c, r, half_h, round_r):
    dxz = np.sqrt((x - c[0]) ** 2 + (z - c[2]) ** 2) - r + round_r
    dy = np.abs(y - c[1]) - half_h + round_r
    outside = np.sqrt(np.maximum(dxz, 0) ** 2 + np.maximum(dy, 0) ** 2)
    return np.minimum(np.maximum(dxz, dy), 0) + outside - round_r


def _robot_sdf(x, y, z, p):
    # slight lean of the upper body
    xl = x - p["lean"] * (y + 0.6)

    base = _cylinder(x, y, z, (0, -0.9, 0), 0.5, 0.06, 0.03)
    legs = np.minimum(
        _capsule(x, y, z, (-0.17, -0.82, 0.0), (-0.16, -0.5, 0.0), 0.1),
        _capsule(x, y, z, (0.17, -0.82, 0.0), (0.16, -0.5, 0.0), 0.1),
    )
    body = _round_box(xl, y, z, (0, -0.2, 0), (0.34, 0.3, 0.25), 0.12)
    if p["belly"]:
        body = _smax(body, -_sphere(xl, y, z, (0, -0.2, 0.33), 0.12), 0.03)

    hs = p["head"]
    head = _round_box(xl, y, z, (0, 0.34, 0), (0.33 * hs, 0.21 * hs, 0.26 * hs), 0.11 * hs)
    eye_z = 0.26 * hs + 0.02
    eyes = np.minimum(
        _sphere(xl, y, z, (-0.12 * hs, 0.36, eye_z), 0.065 * hs),
        _sphere(xl, y, z, (0.12 * hs, 0.36, eye_z), 0.065 * hs),
    )
    head = _smax(head, -eyes, 0.02)

    top = 0.34 + 0.21 * hs
    antenna = np.minimum(
        _capsule(xl, y, z, (0, top - 0.02, 0), (0, top + p["antenna"], 0), 0.025),
        _sphere(xl, y, z, (0, top + p["antenna"] + 0.05, 0), 0.06),
    )

    def arm(side, raise_):
        sx = side * 0.36
        hand = (side * (0.5 + 0.08 * abs(raise_)), -0.32 + raise_ * 0.9, 0.05)
        return np.minimum(
            _capsule(xl, y, z, (sx, -0.02, 0), hand, 0.075),
            _sphere(xl, y, z, hand, 0.1),
        )

    arms = np.minimum(arm(-1, p["arm_l"]), arm(1, p["arm_r"]))

    d = _smin(base, legs, 0.06)
    d = _smin(d, body, 0.08)
    d = _smin(d, head, 0.06)
    d = _smin(d, antenna, 0.03)
    d = _smin(d, arms, 0.05)
    return d.astype(np.float32)
