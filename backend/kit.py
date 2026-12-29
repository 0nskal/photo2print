"""Modelling functions the generated scripts are allowed to use.

Everything returns a ``manifold3d.Manifold``, so solids combine with ``+``
(union), ``-`` (cut) and ``^`` (intersection) and stay watertight.
Millimetres, Z up, the front of the object looks towards -Y.
"""

from __future__ import annotations

import math

import numpy as np
from manifold3d import CrossSection, FillRule, Manifold, Mesh, OpType, triangulate

SEGMENTS = 64
MAX_CELLS = 14_000_000


class KitError(ValueError):
    """A modelling mistake, worded so that Claude can fix it."""


def _ok(solid: Manifold, what: str) -> Manifold:
    if solid.status().name != "NoError":
        raise KitError(f"{what}: invalid geometry ({solid.status().name}).")
    if solid.is_empty():
        raise KitError(f"{what}: the result is empty.")
    return solid


def _segs(r: float) -> int:
    return int(min(160, max(24, 8 * math.sqrt(max(r, 0.1)) * 3)))


# -- solids ----------------------------------------------------------------------

def box(x, y, z, r=0.0):
    """Box centred on X/Y, standing on z = 0. ``r`` rounds every edge."""
    if min(x, y, z) <= 0:
        raise KitError("box: sizes must be positive.")
    r = min(r, x / 2 - 1e-3, y / 2 - 1e-3, z / 2 - 1e-3)
    if r <= 0:
        return Manifold.cube([x, y, z], True).translate([0, 0, z / 2])
    ball = Manifold.sphere(r, _segs(r))
    dx, dy = x / 2 - r, y / 2 - r
    return Manifold.batch_hull([ball.translate([sx * dx, sy * dy, h]) for sx in (-1, 1) for sy in (-1, 1) for h in (r, z - r)])


def slab(x, y, z, r=0.0):
    """Like ``box``, but ``r`` rounds the vertical edges only."""
    r = min(r, x / 2 - 1e-3, y / 2 - 1e-3)
    if r <= 0:
        return box(x, y, z)
    return extrude(rounded_rect(x, y, r), z)


def cylinder(r, h, r_top=None, fillet=0.0):
    """Cylinder or cone frustum on z = 0. ``fillet`` rounds both rims."""
    top = r if r_top is None else r_top
    if h <= 0 or r < 0 or top < 0 or max(r, top) <= 0:
        raise KitError("cylinder: needs h > 0 and a positive radius.")
    f = min(fillet, h / 2 - 1e-3, r - 1e-3, top - 1e-3)
    if f <= 0:
        return Manifold.cylinder(h, r, top, _segs(max(r, top)))
    arc = [math.pi / 2 * i / 8 for i in range(9)]
    pts = [(0, 0)] + [(r - f + f * math.sin(a), f - f * math.cos(a)) for a in arc]
    pts += [(top - f + f * math.cos(a), h - f + f * math.sin(a)) for a in arc] + [(0, h)]
    return revolve(pts)


def sphere(r):
    return Manifold.sphere(r, _segs(r))


def ellipsoid(rx, ry, rz):
    return Manifold.sphere(1.0, _segs(max(rx, ry, rz))).scale([rx, ry, rz])


def capsule(a, b, ra, rb=None):
    """Rounded rod from point ``a`` to point ``b``, tapering from ``ra`` to ``rb``."""
    rb = ra if rb is None else rb
    s = max(16, _segs(max(ra, rb)) // 2)
    return Manifold.batch_hull([Manifold.sphere(ra, s).translate(list(map(float, a))), Manifold.sphere(rb, s).translate(list(map(float, b)))])


def torus(ring, tube_r, degrees=360.0):
    """Ring lying flat, centred on the origin."""
    c = CrossSection.circle(tube_r, _segs(tube_r)).translate([ring, 0])
    return _ok(Manifold.revolve(c, _segs(ring + tube_r) * 2, degrees), "torus")


def tube(points, r, closed=False):
    """Round rod through 3D ``points``. ``r``: one radius, or one per point."""
    p = np.asarray(points, float)
    if p.ndim != 2 or p.shape[1] != 3 or len(p) < 2:
        raise KitError("tube: points must be a list of at least two [x, y, z].")
    radii = np.broadcast_to(np.asarray(r, float), (len(p),))
    s = max(16, _segs(float(radii.max())) // 2)
    balls = [Manifold.sphere(float(q), s).translate(v.tolist()) for v, q in zip(p, radii)]
    pairs = list(zip(balls, balls[1:])) + ([(balls[-1], balls[0])] if closed else [])
    return _ok(Manifold.batch_boolean([Manifold.batch_hull(list(ab)) for ab in pairs], OpType.Add), "tube")


# -- from 2D outlines --------------------------------------------------------------

def _section(points, holes=()):
    outer = CrossSection([np.asarray(points, float)], FillRule.NonZero)
    if outer.area() == 0:
        outer = CrossSection([np.asarray(points, float)[::-1]], FillRule.NonZero)
    for h in holes:
        inner = CrossSection([np.asarray(h, float)], FillRule.NonZero)
        if inner.area() == 0:
            inner = CrossSection([np.asarray(h, float)[::-1]], FillRule.NonZero)
        outer = outer - inner
    return outer


def extrude(points, h, holes=(), twist=0.0, top=1.0, bevel=0.0):
    """Outline in the XY plane pulled up by ``h``. ``top`` scales the upper end,
    ``bevel`` softens the upper and lower rim."""
    c = _section(points, holes)
    if c.is_empty():
        raise KitError("extrude: the outline has no area.")
    b = min(bevel, h / 2 - 1e-3)
    if b > 0:
        steps = [(b - b * math.sin(a), b - b * math.cos(a)) for a in (math.pi / 8 * i for i in range(5))]
        layers = []
        for (inset, z0), (_, z1) in zip(steps, steps[1:] + [(0, b)]):
            if z1 - z0 < 1e-6:
                continue
            sec = c.offset(-inset, _join(), 2.0, 32) if inset > 1e-6 else c
            if not sec.is_empty():
                layers.append(Manifold.extrude(sec, h - 2 * z0).translate([0, 0, z0]))
        layers.append(Manifold.extrude(c, h - 2 * b).translate([0, 0, b]))
        return _ok(Manifold.batch_boolean(layers, OpType.Add), "extrude")
    n = int(abs(twist) / 4) + (8 if top != 1.0 else 0)
    return _ok(Manifold.extrude(c, h, n, twist, (top, top)), "extrude")


def _join():
    from manifold3d import JoinType

    return JoinType.Round


def revolve(profile, degrees=360.0):
    """Lathe: spin a [radius, z] outline around the Z axis."""
    p = np.asarray(profile, float)
    if p[:, 0].min() < -1e-6:
        raise KitError("revolve: radii must not be negative.")
    return _ok(Manifold.revolve(_section(p), _segs(float(p[:, 0].max())) * 2, degrees), "revolve")


def loft(sections):
    """Skin through outlines at rising heights: ``[(z, points), ...]``. Every
    outline needs the same number of points, in the same order."""
    rings = [np.asarray(pts, float) for _, pts in sections]
    zs = [float(z) for z, _ in sections]
    n = len(rings[0])
    if len(rings) < 2 or any(len(r) != n for r in rings):
        raise KitError("loft: give at least two outlines with equal point counts.")
    if any(b <= a for a, b in zip(zs, zs[1:])):
        raise KitError("loft: heights must rise from one outline to the next.")
    x, y = rings[0][:, 0], rings[0][:, 1]
    if float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)) < 0:
        rings = [r[::-1] for r in rings]
    verts = np.vstack([np.column_stack([r, np.full(n, z)]) for r, z in zip(rings, zs)])
    i = np.arange(n)
    j = (i + 1) % n
    tris = []
    for k in range(len(rings) - 1):
        a, b = k * n, (k + 1) * n
        tris += [np.column_stack([a + i, a + j, b + j]), np.column_stack([a + i, b + j, b + i])]
    low, high = np.asarray(triangulate([rings[0]])), np.asarray(triangulate([rings[-1]]))
    tris += [low[:, ::-1], high + (len(rings) - 1) * n]
    return _ok(_from_arrays(verts, np.vstack(tris)), "loft")


def hull(*solids):
    """Tight skin around the given solids."""
    return Manifold.batch_hull(list(solids[0]) if len(solids) == 1 and isinstance(solids[0], (list, tuple)) else list(solids))


def union(*solids):
    items = list(solids[0]) if len(solids) == 1 and isinstance(solids[0], (list, tuple)) else list(solids)
    return Manifold.batch_boolean(items, OpType.Add)


def place(solid, at, normal=(0, 0, 1)):
    """Turn the solid's Z axis towards ``normal`` and move its origin to ``at``."""
    n = np.asarray(normal, float)
    n = n / (np.linalg.norm(n) or 1.0)
    side = np.cross([0.0, 1.0, 0.0] if abs(n[1]) < 0.9 else [1.0, 0.0, 0.0], n)
    side /= np.linalg.norm(side)
    return solid.transform(np.column_stack([side, np.cross(n, side), n, np.asarray(at, float)]))


# -- outlines ------------------------------------------------------------------------

def circle(r, n=64, center=(0, 0)):
    return oval(r, r, n, center)


def oval(rx, ry, n=64, center=(0, 0), power=2.0):
    """Ellipse outline. ``power`` above 2 makes it squarer, below 2 more pointed."""
    a = np.arange(n) * 2 * np.pi / n
    c, s = np.cos(a), np.sin(a)
    e = 2.0 / power
    return np.column_stack([center[0] + rx * np.sign(c) * np.abs(c) ** e, center[1] + ry * np.sign(s) * np.abs(s) ** e])


def rounded_rect(x, y, r, n=10):
    r = min(r, x / 2 - 1e-3, y / 2 - 1e-3)
    out = []
    for k, (sx, sy) in enumerate([(1, 1), (-1, 1), (-1, -1), (1, -1)]):
        for i in range(n + 1):
            a = math.pi / 2 * (k + i / n)
            out.append([sx * (x / 2 - r) + r * math.cos(a), sy * (y / 2 - r) + r * math.sin(a)])
    return np.array(out)


def spline(points, n=48, closed=False):
    """Smooth curve through 2D or 3D points (Catmull-Rom), returned as ``n`` points."""
    p = np.asarray(points, float)
    m = len(p)
    if m < 3:
        raise KitError("spline: needs at least three points.")
    pad = np.vstack([p[-1], p, p[0], p[1]]) if closed else np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    spans = m if closed else m - 1
    t = np.linspace(0, spans, n, endpoint=not closed)
    k = np.minimum(t.astype(int), spans - 1)
    u = (t - k)[:, None]
    a, b, c, d = pad[k], pad[k + 1], pad[k + 2], pad[k + 3]
    return 0.5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u**2 + (3 * b - a - 3 * c + d) * u**3)


# -- organic shapes from distance fields ------------------------------------------------

def smin(a, b, k):
    """Union of two distance fields with a soft seam about ``k`` mm wide."""
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def smax(a, b, k):
    """Intersection with a soft edge. ``smax(a, -b, k)`` carves ``b`` out of ``a``."""
    return -smin(-a, -b, k)


def d_ball(x, y, z, c, r):
    return np.sqrt((x - c[0]) ** 2 + (y - c[1]) ** 2 + (z - c[2]) ** 2) - r


def d_egg(x, y, z, c, r):
    """Ellipsoid with centre ``c`` and radii ``r = (rx, ry, rz)``."""
    px, py, pz = x - c[0], y - c[1], z - c[2]
    k0 = np.sqrt((px / r[0]) ** 2 + (py / r[1]) ** 2 + (pz / r[2]) ** 2)
    k1 = np.sqrt((px / r[0] ** 2) ** 2 + (py / r[1] ** 2) ** 2 + (pz / r[2] ** 2) ** 2)
    return np.where(k1 < 1e-9, -min(r), k0 * (k0 - 1.0) / np.maximum(k1, 1e-9))


def d_rod(x, y, z, a, b, ra, rb=None):
    """Capsule between ``a`` and ``b``, tapering from ``ra`` to ``rb``."""
    rb = ra if rb is None else rb
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    t = np.clip(((x - a[0]) * d[0] + (y - a[1]) * d[1] + (z - a[2]) * d[2]) / max(float(d @ d), 1e-9), 0, 1)
    return np.sqrt((x - a[0] - t * d[0]) ** 2 + (y - a[1] - t * d[1]) ** 2 + (z - a[2] - t * d[2]) ** 2) - (ra + (rb - ra) * t)


def d_box(x, y, z, c, size, r=0.0):
    """Box with centre ``c``, full ``size`` and edge radius ``r``."""
    qx, qy, qz = (np.abs(v - c[i]) - size[i] / 2 + r for i, v in enumerate((x, y, z)))
    out = np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2 + np.maximum(qz, 0) ** 2)
    return out + np.minimum(np.maximum(qx, np.maximum(qy, qz)), 0) - r


def field(fn, lo, hi, step=None):
    """Solid where ``fn(x, y, z) < 0`` inside the box ``lo``..``hi`` (mm)."""
    from skimage.measure import marching_cubes

    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    size = hi - lo
    if (size <= 0).any():
        raise KitError("field: hi must be above lo on every axis.")
    step = float(step) if step else float(size.max()) / 130
    n = np.ceil(size / step).astype(int) + 1
    if float(np.prod(n.astype(float))) > MAX_CELLS:
        raise KitError(f"field: step {step:.2f} mm is too fine for this box, use a larger step or a smaller box.")
    axes = [(lo[i] + step * np.arange(n[i])).astype(np.float32) for i in range(3)]
    x, y, z = np.meshgrid(*axes, indexing="ij", sparse=True)
    d = np.broadcast_to(np.asarray(fn(x, y, z), dtype=np.float32), tuple(n))
    if not np.isfinite(d).all():
        raise KitError("field: the function returned NaN or infinity.")
    if d.min() >= 0:
        raise KitError("field: nothing is inside, the function never goes below zero.")
    d = np.pad(d, 1, constant_values=step)  # closes the shape where it touches the box
    v, f, _, _ = marching_cubes(d, 0.0, gradient_direction="ascent")
    solid = _from_arrays((v - 1) * step + lo, f)
    if solid.volume() < 0:
        solid = _from_arrays((v - 1) * step + lo, f[:, ::-1])
    return _ok(solid, "field").simplify(step * 0.06)


def _from_arrays(verts, tris) -> Manifold:
    mesh = Mesh(np.asarray(verts, np.float32), np.asarray(tris, np.uint32))
    mesh.merge()
    return Manifold(mesh)


SHAPES = {
    f.__name__: f
    for f in (
        box, slab, cylinder, sphere, ellipsoid, capsule, torus, tube, extrude, revolve, loft, hull, union, place,
        circle, oval, rounded_rect, spline,
        smin, smax, d_ball, d_egg, d_rod, d_box, field,
    )
}  # fmt: skip
