"""Small software renderer: Claude checks its own model on these pictures.

No GPU and no OpenGL, so it also works on a headless server. The surface is
sampled into points, projected and depth-sorted.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

BG = np.array([236, 238, 240], float)
AROUND = ((0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (-1, -1), (1, -1), (-1, 1))


def _sample(verts, faces, count, rng):
    tri = verts[faces]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(n, axis=1)
    if area.sum() <= 0:
        return np.zeros((0, 3)), np.zeros((0, 3))
    pick = rng.choice(len(faces), count, p=area / area.sum())
    u, v = rng.random((2, count))
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    t = tri[pick]
    return t[:, 0] + u[:, None] * (t[:, 1] - t[:, 0]) + v[:, None] * (t[:, 2] - t[:, 0]), n[pick] / area[pick][:, None]


def view(parts, azimuth: float, elevation: float, size: int, points: int = 1_700_000) -> Image.Image:
    """``azimuth`` 0 looks at the front, 90 at the object's left (+X) side."""
    rng = np.random.default_rng(1)
    areas = [np.linalg.norm(np.cross(v[f][:, 1] - v[f][:, 0], v[f][:, 2] - v[f][:, 0]), axis=1).sum() for v, f, _ in parts]
    total = sum(areas) or 1.0
    ps, ns, cs = [], [], []
    for (v, f, color), a in zip(parts, areas):
        p, n = _sample(v, f, max(2000, int(points * a / total)), rng)
        ps.append(p)
        ns.append(n)
        cs.append(np.broadcast_to(np.array(color, float), p.shape))
    p, n, c = np.vstack(ps), np.vstack(ns), np.vstack(cs)

    az, el = np.radians(azimuth), np.radians(elevation)
    back = np.array([np.sin(az) * np.cos(el), -np.cos(az) * np.cos(el), np.sin(el)])  # object -> camera
    right = np.array([np.cos(az), np.sin(az), 0.0])
    up = np.cross(back, right)

    every = np.vstack([v for v, _, _ in parts])
    mid = (every.min(0) + every.max(0)) / 2
    radius = np.linalg.norm(every - mid, axis=1).max() or 1.0
    dist = 5 * radius
    q = p - mid
    depth = dist - q @ back
    zoom = size * 0.47 * np.sqrt(dist**2 - radius**2) / radius
    px = (size / 2 + zoom * (q @ right) / depth).astype(int)
    py = (size / 2 - zoom * (q @ up) / depth).astype(int)

    keep = ((n @ back) > -0.1) & (px >= 0) & (px < size - 1) & (py >= 0) & (py < size - 1)
    px, py, depth, n, c = px[keep], py[keep], depth[keep], n[keep], c[keep]
    light = back * 0.82 + up * 0.45 - right * 0.35
    shade = 0.34 + 0.66 * np.clip(n @ (light / np.linalg.norm(light)), 0, 1)
    order = np.argsort(-depth)  # far to near, so the nearest sample is written last
    flat, depth, c = (py * size + px)[order], depth[order], (c * shade[:, None])[order]
    img = np.full((size * size, 3), -1.0)
    zbuf = np.full(size * size, np.inf)
    for shift in (size + 1, size, 1, 0):  # every sample covers 2 x 2 pixels
        near = depth < zbuf[flat + shift]
        img[flat[near] + shift] = c[near]
        zbuf[flat[near] + shift] = depth[near]

    img, zbuf = img.reshape(size, size, 3), zbuf.reshape(size, size)
    # Pinholes between the samples show the far side or nothing: take over the neighbour's pixel
    far = dist + 2 * radius
    zbuf[np.isinf(zbuf)] = far
    for _ in range(2):
        around = np.stack([np.roll(zbuf, s, (0, 1)) for s in AROUND])
        colors = np.stack([np.roll(img, s, (0, 1)) for s in AROUND])
        median = np.sort(around, axis=0)[4]
        pin = zbuf - median > radius * 0.012
        nearest = np.abs(around - median).argmin(0)
        rows, cols = np.nonzero(pin)
        img[pin] = colors[nearest[pin], rows, cols]
        zbuf[pin] = around[nearest[pin], rows, cols]
    hole = zbuf >= far
    # dark lines where depth jumps, they make the shape readable
    z = zbuf
    jump = np.maximum(np.abs(z - np.roll(z, 1, 0)), np.abs(z - np.roll(z, 1, 1))) > radius * 0.06
    img[hole] = BG
    img[jump & ~hole] *= 0.45
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def sheet(parts, azimuth: float, elevation: float) -> Image.Image:
    """One picture: large from the photo's angle, small from four sides."""
    big, small = 640, 320
    out = Image.new("RGB", (big + 2 * small, big), "white")
    out.paste(view(parts, azimuth, elevation, big), (0, 0))
    draw = ImageDraw.Draw(out)
    draw.text((10, 8), f"PHOTO ANGLE az={azimuth:g} el={elevation:g}", fill=(20, 20, 20))
    for i, (name, az, el) in enumerate([("FRONT", 0, 5), ("LEFT SIDE (+X)", 90, 5), ("BACK", 180, 5), ("TOP", 0, 89)]):
        x, y = big + (i % 2) * small, (i // 2) * small
        out.paste(view(parts, az, el, small, 600_000), (x, y))
        draw.text((x + 8, y + 6), name, fill=(20, 20, 20))
    return out
