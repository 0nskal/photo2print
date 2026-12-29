"""Child process: runs one generated script and saves what it built.

``python -I runner.py <script> <out_dir> [<imported.npz>]``. Started by ``sandbox.py``, never
imported by the app. The script is checked against an allowlist first: no
imports, no names or attributes outside the modelling kit, no file access.
"""

from __future__ import annotations

import ast
import contextlib
import io
import json
import math
import sys
import traceback
import types
from pathlib import Path

BUILTINS = {
    n: getattr(__import__("builtins"), n)
    for n in (
        "abs all any bool dict divmod enumerate filter float int len list map max min pow range reversed round set "
        "sorted str sum tuple zip isinstance Exception ValueError True False None"
    ).split()
}  # fmt: skip
NUMPY = (
    "abs add all any arange arccos arcsin arctan arctan2 argmax argmin array asarray atleast_2d broadcast_to ceil clip "
    "column_stack concatenate cos cosh cross cumsum deg2rad degrees diff dot e exp eye float32 float64 floor full "
    "full_like hstack hypot int32 interp isfinite linspace log logical_and logical_not logical_or max maximum mean "
    "meshgrid min minimum mod newaxis ones ones_like outer pi power rad2deg radians repeat roll round sign sin sinh sort "
    "sqrt square stack sum tan tanh tile vstack where zeros zeros_like"
).split()  # fmt: skip
SOLID = (
    "translate rotate scale mirror transform hull simplify refine split_by_plane trim_by_plane volume surface_area "
    "bounding_box decompose is_empty warp_batch"
).split()  # fmt: skip
ARRAY = "T shape size ndim astype copy flatten max mean min ravel reshape round sum tolist".split()
CONTAINER = "append clear extend get index insert items keys pop reverse sort update values add count".split()
MATH = [n for n in dir(math) if not n.startswith("_")]
ATTRIBUTES = set(NUMPY) | set(SOLID) | set(ARRAY) | set(CONTAINER) | set(MATH)
FORBIDDEN = (ast.ClassDef, ast.AsyncFunctionDef, ast.Await, ast.Global, ast.Nonlocal, ast.With, ast.AsyncWith, ast.Match, ast.Yield, ast.YieldFrom)


class ScriptError(Exception):
    pass


def check(source: str) -> ast.Module:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ScriptError(f"Syntax error on line {exc.lineno}: {exc.msg}") from None
    # `import math` and `import numpy as np` are harmless habits: both are already there
    tree.body = [
        s for s in tree.body
        if not (isinstance(s, ast.Import) and all((a.name, a.asname) in (("math", None), ("numpy", "np")) for a in s.names))
    ]  # fmt: skip
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            raise ScriptError(f"Line {line}: imports are not available, use the kit, np and math.")
        if isinstance(node, FORBIDDEN):
            raise ScriptError(f"Line {line}: {type(node).__name__} is not available here.")
        if isinstance(node, ast.Attribute) and node.attr not in ATTRIBUTES:
            raise ScriptError(f"Line {line}: .{node.attr} is not available here.")
        names = [node.id] if isinstance(node, ast.Name) else [node.arg] if isinstance(node, ast.arg) else []
        names += [node.name] if isinstance(node, (ast.FunctionDef, ast.ExceptHandler)) and node.name else []
        if any(n.startswith("__") for n in names):
            raise ScriptError(f"Line {line}: names starting with __ are not available.")
    return tree


def limit() -> None:
    try:
        import resource
    except ImportError:  # Windows: the parent's timeout still applies
        return
    for what, value in ((resource.RLIMIT_CPU, 120), (resource.RLIMIT_AS, 6 * 1024**3), (resource.RLIMIT_FSIZE, 200 * 1024**2)):
        with contextlib.suppress(ValueError, OSError):
            resource.setrlimit(what, (value, value))


def color_of(value) -> tuple[int, int, int]:
    s = str(value).lstrip("#")
    try:
        if len(s) == 3:
            s = "".join(c * 2 for c in s)
        if len(s) != 6:
            raise ValueError
        return tuple(int(s[i : i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        raise ScriptError(f"Color {value!r} must look like '#d9a441'.") from None


def run(source: str, imported: Path | None = None) -> dict:
    import numpy as np
    from manifold3d import Manifold, Mesh

    import kit

    parts: list[dict] = []
    params: list[dict] = []
    hinges: list[dict] = []
    turned: dict[str, list[float]] = {}
    steps: list[str] = []
    needs: list[dict] = []
    camera = {"azimuth": 25.0, "elevation": 15.0}
    named = {"title": ""}

    def solid_only(what, solid):
        if not isinstance(solid, Manifold):
            raise ScriptError(f"{what}: expected a solid, got {type(solid).__name__}.")
        if solid.is_empty() or solid.volume() <= 0:
            raise ScriptError(f"{what}: the solid is empty.")

    def part(name, solid, color="#c9ced6", piece="main"):
        solid_only(f"part({name!r})", solid)
        parts.append({"name": str(name)[:60], "solid": solid, "color": color_of(color), "piece": str(piece)[:40]})

    def cut(solid, piece=None):
        solid_only("cut", solid)
        for p in parts:
            if piece is None or p["piece"] == piece:
                p["solid"] = p["solid"] - solid
        parts[:] = [p for p in parts if not p["solid"].is_empty()]

    def param(name, value, lo, hi, label=""):
        if not lo <= value <= hi:
            raise ScriptError(f"param({name!r}): {value} is outside {lo}..{hi}.")
        params.append({"name": str(name), "value": value, "lo": lo, "hi": hi, "label": str(label or name)[:60], "whole": isinstance(value, int)})
        return value

    def hinge(piece, parent, at, axis, lo=None, hi=None):
        limits = None if lo is None or hi is None else [float(lo), float(hi)]
        hinges.append({"piece": str(piece), "parent": str(parent), "at": [float(v) for v in at], "axis": [float(v) for v in axis], "limits": limits})

    def print_turned(piece, x=0, y=0, z=0):
        turned[str(piece)] = [float(x), float(y), float(z)]

    def photo_view(azimuth, elevation=10):
        camera.update(azimuth=float(azimuth), elevation=float(elevation))

    def title(text):
        named["title"] = str(text)[:60]

    def step(text):
        steps.append(str(text)[:400])

    def need(what, count=1):
        needs.append({"what": str(what)[:100], "count": count})

    scope = {
        "__builtins__": {**BUILTINS, "print": print},
        "math": math,
        "np": types.SimpleNamespace(**{n: getattr(np, n) for n in NUMPY}),
        **{f.__name__: f for f in (title, part, cut, param, hinge, print_turned, photo_view, step, need)},
        **kit.SHAPES,
    }
    if imported:
        with np.load(imported) as z:
            scope["imported"] = Manifold(Mesh(z["v"], z["f"]))
    exec(compile(check(source), "model.py", "exec"), scope)  # noqa: S102  allowlisted above
    if not parts:
        raise ScriptError("The script never called part(...), so there is no model.")
    if len(parts) > 80:
        raise ScriptError("Too many parts (80 at most), merge the small ones.")
    pieces = list(dict.fromkeys(p["piece"] for p in parts))
    for h in hinges:
        if h["piece"] not in pieces or h["parent"] not in pieces or h["piece"] == h["parent"]:
            raise ScriptError(f"hinge: pieces {h['piece']!r} and {h['parent']!r} must be two different names used in part(..., piece=...).")
    return {**named, "parts": parts, "pieces": pieces, "camera": camera, "params": params, "hinges": hinges, "turned": turned, "steps": steps[:30], "needs": needs[:30]}


def tip_angle(solid) -> float:
    """How far the object can be tilted before it falls over, in degrees."""
    import numpy as np

    mesh = solid.to_mesh()
    v, f = np.asarray(mesh.vert_properties)[:, :3].astype(float), np.asarray(mesh.tri_verts)
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    vol = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6
    center = ((a + b + c) / 4 * vol[:, None]).sum(0) / vol.sum()
    foot = solid.slice(0.15).hull().to_polygons()
    if not foot or center[2] <= 0:
        return 0.0
    p = np.asarray(foot[0], float)
    q = np.roll(p, -1, 0)
    e = q - p
    inside = (e[:, 0] * (center[1] - p[:, 1]) - e[:, 1] * (center[0] - p[:, 0])) / np.maximum(np.linalg.norm(e, axis=1), 1e-9)
    return round(max(0.0, math.degrees(math.atan2(float(inside.min()), float(center[2])))), 1)


def save(result: dict, out: Path) -> dict:
    import numpy as np
    from manifold3d import Manifold, OpType

    import render

    parts = result["parts"]
    whole = Manifold.batch_boolean([p["solid"] for p in parts], OpType.Add)
    b = whole.bounding_box()
    size = [b[3] - b[0], b[4] - b[1], b[5] - b[2]]
    if max(size) > 2000 or max(size) < 1:
        raise ScriptError(f"The model is {max(size):.1f} mm long. Units are millimetres, check the scale.")
    shift = [-(b[0] + b[3]) / 2, -(b[1] + b[4]) / 2, -b[2]]  # centred, standing on z = 0
    for h in result["hinges"]:
        h["at"] = [h["at"][i] + shift[i] for i in range(3)]

    # colours must not share space: where parts overlap, the later one wins
    solids = [p["solid"].translate(shift) for p in parts]
    drawn, data, listed = [], {}, []
    for i, p in enumerate(parts):
        rest = solids[i + 1 :]
        own = solids[i] - Manifold.batch_boolean(rest, OpType.Add) if rest else solids[i]
        own = own.simplify(0.01)
        if own.is_empty():
            continue
        shaded = own.calculate_normals(0, 40).to_mesh()
        props = np.asarray(shaded.vert_properties)
        k = len(listed)
        data[f"p{k}_v"], data[f"p{k}_n"] = props[:, :3].astype(np.float32), props[:, 3:6].astype(np.float32)
        data[f"p{k}_f"] = np.asarray(shaded.tri_verts).astype(np.uint32)
        drawn.append((data[f"p{k}_v"].astype(float), data[f"p{k}_f"], p["color"]))
        ob = own.bounding_box()
        listed.append({
            "name": p["name"], "color": "#%02x%02x%02x" % p["color"], "piece": p["piece"],
            "dims": [round(ob[j + 3] - ob[j], 1) for j in range(3)], "volume_cm3": round(own.volume() / 1000, 2),
        })  # fmt: skip

    # every printed piece turned as asked and laid out in rows
    pieces, laid_out, x, y, row = [], [], 0.0, 0.0, 0.0
    for name in result["pieces"]:
        solid = Manifold.batch_boolean([s for s, p in zip(solids, parts) if p["piece"] == name], OpType.Add).simplify(0.01)
        volume = solid.volume()
        turn = result["turned"].get(name, [0.0, 0.0, 0.0])
        laid = solid.rotate(turn)
        lb = laid.bounding_box()
        wide, deep = lb[3] - lb[0], lb[4] - lb[1]
        if x > 0 and x + wide > 170:
            x, y, row = 0.0, y + row + 5, 0.0
        move = [x - lb[0], y - lb[1], -lb[2]]
        laid = laid.translate(move)
        x, row = x + wide + 5, max(row, deep)
        laid_out.append(laid)
        pieces.append({
            "name": name, "turn": turn, "move": move, "volume_cm3": round(volume / 1000, 2),
            "dims": [round(lb[j + 3] - lb[j], 1) for j in range(3)],
            "foot_cm2": round(laid.slice(0.15).area() / 100, 2),
            "islands": len([q for q in solid.decompose() if q.volume() > volume * 1e-5]),
        })  # fmt: skip
    boxes = np.array([m.bounding_box() for m in laid_out])
    middle = [float(boxes[:, i].min() + boxes[:, i + 3].max()) / 2 for i in (0, 1)]
    bed = [round(float(boxes[:, i + 3].max() - boxes[:, i].min()), 1) for i in range(3)]
    for k, (piece, laid) in enumerate(zip(pieces, laid_out)):
        piece["move"] = [piece["move"][0] - middle[0], piece["move"][1] - middle[1], piece["move"][2]]
        mesh = laid.translate([-middle[0], -middle[1], 0]).to_mesh()
        data[f"s{k}_v"] = np.asarray(mesh.vert_properties)[:, :3].astype(np.float32)
        data[f"s{k}_f"] = np.asarray(mesh.tri_verts).astype(np.uint32)

    np.savez(out / "model.npz", **data)
    cam = result["camera"]
    render.sheet(drawn, cam["azimuth"], cam["elevation"]).save(out / "sheet.png")
    render.view(drawn, cam["azimuth"], cam["elevation"], 360, 700_000).save(out / "thumb.png")
    return {
        "title": result["title"],
        "parts": listed,
        "pieces": pieces,
        "params": result["params"],
        "hinges": result["hinges"],
        "steps": result["steps"],
        "needs": result["needs"],
        "camera": cam,
        "dims": [round(s, 1) for s in size],
        "bed": bed,
        "volume_cm3": round(sum(p["volume_cm3"] for p in pieces), 2),
        "tip_deg": tip_angle(whole.translate(shift)),
        "faces": sum(len(data[f"s{k}_f"]) for k in range(len(pieces))),
    }


def main() -> None:
    script, out = Path(sys.argv[1]), Path(sys.argv[2])
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # kit and render; -I left it out
    limit()
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            imported = Path(sys.argv[3]) if len(sys.argv) > 3 else None
            report = {"ok": True, **save(run(script.read_text("utf-8"), imported), out)}
    except ScriptError as exc:
        report = {"ok": False, "error": str(exc)}
    except MemoryError:
        report = {"ok": False, "error": "Out of memory: use a coarser field() step or fewer copies."}
    except Exception as exc:
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename == "model.py"]
        report = {"ok": False, "error": f"{f'Line {lines[-1]}: ' if lines else ''}{type(exc).__name__}: {exc}"[:1500]}
    report["log"] = log.getvalue()[-1500:]
    (out / "report.json").write_text(json.dumps(report), "utf-8")


if __name__ == "__main__":
    main()
