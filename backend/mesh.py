"""Files for the preview and for the slicer, and reading models from files.

``model.glb``   coloured parts as assembled, Y up, for the 3D view
``print.stl``   pieces turned and laid out on the bed, one shape
``print.3mf``   the same layout, parts separate and coloured
``print.obj``   the same layout as OBJ
All in millimetres.
"""

from __future__ import annotations

import io
import json
import struct
import zipfile
from pathlib import Path
from xml.sax.saxutils import quoteattr

import numpy as np
import trimesh

from .sandbox import Build

DOWNLOADS = {"3mf": "print.3mf", "stl": "print.stl", "obj": "print.obj", "py": "model.py"}


class ModelFileError(ValueError):
    pass


def turn_matrix(deg) -> np.ndarray:
    """Same order as Manifold.rotate: X first, then Y, then Z."""
    x, y, z = np.radians(deg)
    rx = np.array([[1, 0, 0], [0, np.cos(x), -np.sin(x)], [0, np.sin(x), np.cos(x)]])
    ry = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
    rz = np.array([[np.cos(z), -np.sin(z), 0], [np.sin(z), np.cos(z), 0], [0, 0, 1]])
    return rz @ ry @ rx


def write_glb(build: Build) -> None:
    """Written by hand: one node per part, in order, with our own normals."""
    data = build.arrays()
    gltf = {
        "asset": {"version": "2.0", "generator": "Unflat"}, "scene": 0, "scenes": [{"nodes": []}],
        "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [],
    }  # fmt: skip
    blob = bytearray()

    def add(array: np.ndarray, target: int, kind: str, ctype: int, bounds: bool = False) -> int:
        gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": array.nbytes, "target": target})
        blob.extend(array.tobytes())
        acc = {"bufferView": len(gltf["bufferViews"]) - 1, "componentType": ctype, "count": array.size if kind == "SCALAR" else len(array), "type": kind}
        if bounds:
            acc |= {"min": array.min(0).tolist(), "max": array.max(0).tolist()}
        gltf["accessors"].append(acc)
        return len(gltf["accessors"]) - 1

    for i, part in enumerate(build.report["parts"]):
        v, n = (data[f"p{i}_{k}"][:, [0, 2, 1]] * np.array([1, 1, -1], np.float32) for k in "vn")
        rgb = [int(part["color"][j : j + 2], 16) / 255 for j in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        gltf["materials"].append({"pbrMetallicRoughness": {"baseColorFactor": [*linear, 1], "metallicFactor": 0, "roughnessFactor": 0.62}})
        attributes = {"POSITION": add(v, 34962, "VEC3", 5126, True), "NORMAL": add(n, 34962, "VEC3", 5126)}
        index = add(data[f"p{i}_f"].ravel(), 34963, "SCALAR", 5125)
        gltf["meshes"].append({"primitives": [{"attributes": attributes, "indices": index, "material": i}]})
        gltf["nodes"].append({"mesh": i, "name": f"part{i}"})
        gltf["scenes"][0]["nodes"].append(i)
    gltf["buffers"] = [{"byteLength": len(blob)}]
    head = json.dumps(gltf, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    blob += b"\0" * (-len(blob) % 4)
    with open(build.dir / "model.glb", "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(head) + len(blob)))
        f.write(struct.pack("<I4s", len(head), b"JSON") + head)
        f.write(struct.pack("<I4s", len(blob), b"BIN\0") + blob)


def _write_3mf(build: Build, path: Path) -> None:
    data, report = build.arrays(), build.report
    colors = list(dict.fromkeys(p["color"] for p in report["parts"]))
    xml = [
        '<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" '
        'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources><basematerials id="1">',
        *(f'<base name="{c}" displaycolor="{c.upper()}FF"/>' for c in colors),
        "</basematerials>",
    ]
    members: dict[str, list[int]] = {}
    for i, part in enumerate(report["parts"]):
        v, back = np.unique(data[f"p{i}_v"], axis=0, return_inverse=True)  # the preview splits vertices at edges
        f = back.reshape(-1)[data[f"p{i}_f"]]
        f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
        xml.append(f'<object id="{i + 2}" name={quoteattr(part["name"])} type="model" pid="1" pindex="{colors.index(part["color"])}"><mesh><vertices>')
        xml.extend('<vertex x="%.7g" y="%.7g" z="%.7g"/>' % tuple(p) for p in v.tolist())
        xml.append("</vertices><triangles>")
        xml.extend('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(t) for t in f.tolist())
        xml.append("</triangles></mesh></object>")
        members.setdefault(part["piece"], []).append(i + 2)
    items, next_id = [], len(report["parts"]) + 2
    title = report.get("title") or "Unflat"
    for piece in report["pieces"]:
        name = title if len(report["pieces"]) == 1 else piece["name"]
        xml.append(f'<object id="{next_id}" name={quoteattr(name)} type="model"><components>')
        xml.extend(f'<component objectid="{k}"/>' for k in members.get(piece["name"], []))
        xml.append("</components></object>")
        # 3MF multiplies row vectors, so the rotation goes in transposed
        m = [*turn_matrix(piece["turn"]).T.ravel(), *piece["move"]]
        items.append(f'<item objectid="{next_id}" transform="{" ".join(f"{x:.6g}" for x in m)}"/>')
        next_id += 1
    xml += ["</resources><build>", *items, "</build></model>"]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')  # fmt: skip
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')  # fmt: skip
        z.writestr("3D/3dmodel.model", "".join(xml))


def download(build: Build, kind: str) -> Path:
    """The file is made on first request and kept."""
    path = build.dir / DOWNLOADS[kind]
    if path.exists():
        return path
    if kind == "3mf":
        _write_3mf(build, path)
        return path
    data = build.arrays()
    count = len(build.report["pieces"])
    whole = trimesh.util.concatenate([trimesh.Trimesh(data[f"s{i}_v"], data[f"s{i}_f"], process=False) for i in range(count)])
    whole.export(path)
    return path


def read_model(raw: bytes, suffix: str) -> tuple[np.ndarray, np.ndarray]:
    """STL, 3MF or OBJ -> closed mesh, or ModelFileError with a code."""
    from manifold3d import Manifold, Mesh

    try:
        mesh = trimesh.load(io.BytesIO(raw), file_type=suffix.lstrip("."), force="mesh")
        mesh.merge_vertices(merge_norm=True, merge_tex=True)
    except Exception as exc:
        raise ModelFileError("unreadable_model") from exc
    if not isinstance(mesh, trimesh.Trimesh) or not len(mesh.faces):
        raise ModelFileError("unreadable_model")
    if not mesh.is_watertight:
        trimesh.repair.fill_holes(mesh)
    trimesh.repair.fix_normals(mesh)
    v, f = np.asarray(mesh.vertices, np.float32), np.asarray(mesh.faces, np.uint32)
    solid = Manifold(Mesh(v, f))
    if solid.status().name != "NoError" or solid.volume() <= 0:
        raise ModelFileError("open_model")
    return v, f
