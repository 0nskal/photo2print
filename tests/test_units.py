import numpy as np
import trimesh

from backend import mesh
from backend.engines import load_engine
from backend.progress import PaceMemory, ProgressTracker


def test_progress_is_monotonic_and_reaches_one():
    plan = ["background", "diffusion", "decoding", "postprocess"]
    tr = ProgressTracker(plan, {"background": 1, "diffusion": 10, "decoding": 5, "postprocess": 1})
    now, last = 0.0, 0.0
    for stage in plan:
        for i in range(11):
            tr.update(stage, i / 10, now)
            assert tr.progress >= last
            last = tr.progress
            now += 0.5
    assert tr.progress == 1.0


def test_eta_counts_down_smoothly():
    tr = ProgressTracker(["diffusion", "decoding"], {"diffusion": 20, "decoding": 10})
    tr.update("diffusion", 0.0, 0.0)
    etas = []
    for step in range(1, 11):
        now = step * 1.0
        tr.update("diffusion", step / 20, now)
        etas.append(tr.eta(now))
    assert all(e is not None for e in etas)
    # no wild jumps between consecutive readings
    assert all(abs(a - b) < 5 for a, b in zip(etas, etas[1:]))


def test_pace_memory_scales_estimates():
    pace = PaceMemory()
    pace.learn("diffusion", 10, 20)
    assert pace.factor("diffusion") == 2.0
    assert pace.factor("decoding") == 2.0  # unknown stage uses the average


def test_postprocess_keeps_watertight(tmp_path):
    raw = trimesh.creation.icosphere(subdivisions=5)  # 10k faces
    stats = mesh.postprocess(raw, max_faces=3000, target_mm=50, out_dir=tmp_path)
    assert stats.watertight and stats.faces <= 3100 and stats.raw_faces == len(raw.faces)
    assert stats.dims_unit == "mm" and max(stats.dims) == 50
    stl = trimesh.load(tmp_path / "model.stl")
    assert abs(stl.bounds[0][2]) < 1e-6  # sits on the build plate, Z-up
    assert np.allclose(stl.extents.max(), 50, atol=0.01)


def test_engine_falls_back_to_mock(monkeypatch):
    monkeypatch.setenv("P2P_ENGINE", "hunyuan")
    choice = load_engine()
    assert choice.engine.name == "mock"
    assert choice.requested == "hunyuan" and choice.fallback_reason


def test_engine_mock_explicit(monkeypatch):
    monkeypatch.setenv("P2P_ENGINE", "mock")
    choice = load_engine()
    assert choice.engine.name == "mock" and choice.fallback_reason is None
