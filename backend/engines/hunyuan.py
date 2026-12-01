"""Hunyuan3D engine (NOT IMPLEMENTED YET).

This file is the hand-off point for the GPU implementation. The rest of the app
(API, queue, progress %, ETA, mesh post-processing, exports, UI) already works
with the mock engine and needs no changes. Implement the methods below so they
behave like ``MockEngine`` in ``mock.py`` and the app switches over by itself
(``P2P_ENGINE=hunyuan``, the default, falls back to mock only while
``probe()`` says Hunyuan is unavailable or this class raises
``NotImplementedError``).

What to implement
-----------------

Models
    * single photo: ``tencent/Hunyuan3D-2.1`` (shape only, package ``hy3dshape``
      from the Hunyuan3D-2.1 repo). Pipeline:
      ``hy3dshape.pipelines.Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(
      "tencent/Hunyuan3D-2.1")``.
    * multi view: ``tencent/Hunyuan3D-2mv`` (package ``hy3dgen`` from the
      Hunyuan3D-2 repo), ``subfolder="hunyuan3d-dit-v2-mv"``. Its ``image``
      argument is a dict ``{"front": img, "back": img, "left": img,
      "right": img}`` with the views that exist. Check the left/right
      convention against the official example and swap if needed: the UI puts
      "left" on the left of the object as seen from the front.
    * no texture pipeline, ever. Shape only.
    * weights come from the official Hugging Face repos, downloaded by the
      installer (``install.ps1`` / ``install.sh``), never shipped in this repo.
      Respect ``HF_HOME`` / ``P2P_MODELS_DIR`` if set.

``health()``  (cheap, never loads weights)
    ``ready``: torch sees a CUDA device and at least one model is installed.
    ``gpu``: ``{"name": torch.cuda.get_device_name(0), "vram_gb": total/1024**3}``
    rounded to 1 decimal. ``models``: check the HF cache
    (``huggingface_hub.try_to_load_from_cache`` or ``scan_cache_dir``) for each
    repo and report ``"installed"`` / ``"missing"``. ``detail``: one plain
    sentence when not ready (for example "No NVIDIA GPU found").

``will_load_model(settings)``
    True when the pipeline for ``settings.mode`` is not in memory yet. Keep at
    most one pipeline on the GPU at a time (12 GB cards cannot hold both);
    switching mode unloads the other one (``del``, ``torch.cuda.empty_cache()``).

``estimate(settings)``
    Seconds per stage for the ETA before any job ran. Measured on an
    RTX 4070 with the Gradio prototype: about 90-120 s per generation at
    50 steps / 256, first model load about 20-30 s. Split it roughly as
    diffusion 55 %, decoding 25 %, the rest small. The runner learns the real
    pace after the first job, so this only has to be in the right ballpark.

``run(job, images, settings, report, cancelled)``
    1. ``background`` (only if ``settings.remove_bg``): run the package's
       ``BackgroundRemover`` (rembg) on every view, report per view.
       If ``remove_bg`` is off, still convert to RGBA the way the pipeline
       expects.
    2. ``loading_model`` (only if needed): ``from_pretrained`` with fp16,
       ``.to("cuda")``. Report coarse progress (0, then 1).
    3. ``diffusion``: call the pipeline with ``num_inference_steps=settings.steps``,
       ``guidance_scale=settings.guidance``,
       ``octree_resolution=settings.octree_resolution``,
       ``generator=torch.Generator("cuda").manual_seed(job.seed)``,
       ``output_type="trimesh"``. Report every step with
       ``detail={"step": i, "total": steps}``. Progress hooks: use the
       pipeline's step callback if the installed version has one; otherwise
       wrap the ``tqdm`` the pipeline module imports (monkeypatch the
       module-level name with a wrapper that forwards ``update()`` to
       ``report``). Check ``cancelled()`` every step and raise ``Cancelled``.
    4. ``decoding``: the volume decoder also iterates under ``tqdm``
       ("Volume Decoding", about 7134 chunks at 256). Wrap it the same way and
       report ``detail={"chunk": i, "total": n}``, throttled is fine (the
       runner throttles SSE anyway). Cancelling here may only take effect
       after the decoder finishes; that is acceptable (best effort).
    5. Clean up: remove floaters and degenerate faces with the package's
       ``FloaterRemover`` / ``DegenerateFaceRemover``. Do NOT reduce faces
       here; ``backend/mesh.py`` does decimation, scaling and export.
    6. ``return EngineResult(mesh=trimesh_mesh)`` (Y-up, as the pipeline
       returns it).

    Errors: catch ``torch.cuda.OutOfMemoryError`` and raise
    ``EngineError("Not enough GPU memory. Try a lower mesh resolution (256) or "
    "close other apps using the GPU.", code="out_of_memory")``. Always
    ``torch.cuda.empty_cache()`` in a ``finally``.

Threading: ``run`` is called from a single worker thread, one job at a time.
"""

from __future__ import annotations

import importlib.util

from .base import Settings


def probe() -> tuple[bool, str | None]:
    """Is the Hunyuan stack importable at all? Never imports torch eagerly."""
    missing = [m for m in ("torch", "hy3dshape") if importlib.util.find_spec(m) is None]
    if missing:
        return False, f"Hunyuan3D is not installed (missing Python packages: {', '.join(missing)})."
    return True, None


class HunyuanEngine:
    name = "hunyuan"

    def __init__(self) -> None:
        raise NotImplementedError("Hunyuan engine is not implemented yet, see backend/engines/hunyuan.py")

    def health(self) -> dict:
        raise NotImplementedError

    def will_load_model(self, settings: Settings) -> bool:
        raise NotImplementedError

    def estimate(self, settings: Settings) -> dict[str, float]:
        raise NotImplementedError

    def run(self, job, images, settings, report, cancelled):
        raise NotImplementedError
