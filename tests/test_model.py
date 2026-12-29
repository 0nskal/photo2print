"""Scripts, the sandbox, files and the strength check."""
import io

import numpy as np
import pytest
import trimesh

from backend import mesh, sandbox, stress
from backend.projects import set_params
from tests.conftest import BRACKET


def test_report_describes_the_model(bracket):
    r = bracket.report
    assert r["title"] == "Bracket"
    assert [p["name"] for p in r["parts"]] == ["Plate", "Peg"]
    assert r["dims"] == pytest.approx([30, 20, 20], abs=0.1)
    assert r["params"][0]["name"] == "wide" and r["params"][0]["hi"] == 60
    assert r["needs"] == [{"what": "M3 screw", "count": 2}] and r["steps"] == ["Print it flat."]
    assert [(p["name"], p["islands"]) for p in r["pieces"]] == [("main", 1)]
    assert r["tip_deg"] > 30
    assert bracket.sheet[:4] == b"\x89PNG"


@pytest.mark.parametrize(
    "line",
    [
        "import os",
        "().__class__.__bases__",
        "open('/etc/passwd')",
        "getattr(box, 'x')",
        "'{0.__class__}'.format(box)",
        "np.load('x.npy')",
        "eval('1')",
        "match box:\n    case object(__class__=c):\n        pass",
    ],
)
def test_sandbox_refuses(line, tmp_path):
    built = sandbox.build(f"{line}\npart('A', box(5, 5, 5), color='#ffffff')", tmp_path)
    assert not built.ok and built.error


def test_sandbox_explains_mistakes(tmp_path):
    assert "part" in sandbox.build("x = 1", tmp_path / "a").error
    assert "positive" in sandbox.build("part('A', box(0, 5, 5), color='#ffffff')", tmp_path / "b").error


def test_sandbox_stops_endless_scripts(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "TIMEOUT_S", 2)
    assert not sandbox.build("while True:\n    pass", tmp_path).ok


def test_sandbox_does_not_see_the_key(tmp_path, monkeypatch):
    seen = []
    real = sandbox.subprocess.Popen

    def spy(*args, **kwargs):
        seen.append(kwargs["env"])  # None would mean: inherit everything
        return real(*args, **kwargs)

    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")
    monkeypatch.setattr(sandbox.subprocess, "Popen", spy)
    assert sandbox.build(BRACKET, tmp_path).ok
    assert len(seen) == 1 and seen[0] is not None and "ANTHROPIC_API_KEY" not in seen[0]


@pytest.mark.parametrize("kind", ["3mf", "stl", "obj"])
def test_files_are_closed_and_in_millimetres(bracket, kind):
    path = mesh.download(bracket, kind)
    loaded = trimesh.load(io.BytesIO(path.read_bytes()), file_type=kind, force="mesh")
    loaded.merge_vertices()
    assert loaded.is_watertight
    assert np.ptp(loaded.vertices, axis=0) == pytest.approx([30, 20, 20], abs=0.1)
    assert loaded.vertices[:, 2].min() == pytest.approx(0, abs=0.01)


def test_model_survives_a_round_trip(bracket):
    v, f = mesh.read_model(mesh.download(bracket, "stl").read_bytes(), ".stl")
    assert np.ptp(v, axis=0) == pytest.approx([30, 20, 20], abs=0.1) and len(f) > 20


def test_small_holes_are_closed_and_open_shells_refused():
    box = trimesh.creation.box((10, 10, 10))
    box.update_faces(np.arange(len(box.faces)) > 1)
    assert len(mesh.read_model(box.export(file_type="stl"), ".stl")[1]) == 12
    half = trimesh.creation.icosphere(subdivisions=3, radius=10)
    half.update_faces(half.triangles_center[:, 2] > 0)
    with pytest.raises(mesh.ModelFileError) as e:
        mesh.read_model(half.export(file_type="stl"), ".stl")
    assert str(e.value) == "open_model"


def test_set_params_only_touches_the_number():
    out = set_params(BRACKET, [{"name": "wide", "value": 30, "lo": 20, "hi": 60, "whole": False}], {"wide": 45.5})
    assert 'param("wide", 45.5, 20, 60, "Width")' in out
    assert out.count("\n") == BRACKET.count("\n")


def test_beam_matches_the_textbook(tmp_path):
    # a 100 x 10 x 10 mm beam fixed at its back end, 1 kg at the tip
    beam = sandbox.build("part('Beam', box(10, 100, 10).translate([0, -50, 0]), color='#ffffff')", tmp_path)
    r = stress.analyse(beam, "main", [0, -99.5, 10], [0, 0, -1], 1.0, "back", "pla")
    force, inertia = 9.81, 10**4 / 12
    assert r["stress_mpa"] == pytest.approx(force * 100 * 5 / inertia, rel=0.35)
    assert r["holds_kg"] == pytest.approx(r["safety"], rel=0.01)
    assert 0 < r["sag_mm"] < 5
