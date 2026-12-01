"""Engine interface.

An engine turns one or more photos into a raw, watertight triangle mesh. That is
all it does. Everything else lives outside the engine:

* overall progress %, stage weights and ETA       -> ``backend/progress.py``
* queueing, cancellation plumbing, SSE             -> ``backend/jobs.py``
* decimation, scaling, orientation, STL/GLB/OBJ    -> ``backend/mesh.py``

So an engine only has to call ``report(stage, stage_progress, message)`` while it
works and check ``cancelled()`` between expensive steps.

Stages an engine may report, in this order (skip the ones that do not apply):

``background``     background removal (only when ``settings.remove_bg``)
``loading_model``  loading weights into VRAM (only when not loaded yet)
``diffusion``      diffusion sampling, ``settings.steps`` steps
``decoding``       volume decoding + surface extraction (marching cubes)

``queued``, ``postprocess``, ``done`` and ``error`` are emitted by the job runner,
never by the engine.

Coordinate convention for the returned mesh: Y is up, the model is roughly
centred on the origin and fits in a [-1, 1] cube (this is what Hunyuan3D
returns). ``backend/mesh.py`` puts it on the build plate and turns it Z-up for
STL/OBJ.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Protocol

from PIL import Image

Stage = Literal["background", "loading_model", "diffusion", "decoding"]

# report(stage, stage_progress 0..1, human readable message, optional detail dict)
# ``detail`` is optional structured data the UI can localise, e.g.
# {"step": 12, "total": 50} for diffusion or {"chunk": 300, "total": 7134} for decoding.
ReportFn = Callable[..., None]
CancelledFn = Callable[[], bool]

VIEWS = ("front", "back", "left", "right")


class Cancelled(Exception):
    """Raise from inside ``Engine.run`` when ``cancelled()`` returned True."""


class EngineError(Exception):
    """A failure the user can act on. ``message`` is shown in the UI as is."""

    def __init__(self, message: str, code: str = "engine_error"):
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class Settings:
    mode: Literal["single", "multi"] = "single"
    steps: int = 50
    guidance: float = 5.0
    octree_resolution: int = 256
    seed: int = -1  # -1 = random; the runner resolves it before calling the engine
    remove_bg: bool = True
    max_faces: int = 200_000  # 0 = keep the raw mesh
    target_mm: float = 0.0  # 0 = keep model units
    demo: bool = False  # force the mock engine for this job (UI "try demo" button)


@dataclass
class Job:
    id: str
    settings: Settings
    seed: int  # resolved seed, always >= 0


@dataclass
class EngineResult:
    mesh: Any  # trimesh.Trimesh, Y-up, watertight if at all possible
    extra: dict = field(default_factory=dict)


class Engine(Protocol):
    name: str  # "mock" | "hunyuan"

    def health(self) -> dict:
        """Cheap, must not load models.

        Returns ``{"ready": bool, "gpu": {"name": str, "vram_gb": float} | None,
        "models": {"single": "installed"|"missing", "multi": "installed"|"missing"},
        "detail": str | None}``. ``detail`` explains why ``ready`` is False.
        """

    def will_load_model(self, settings: Settings) -> bool:
        """True if ``run`` is going to load weights first (used to plan progress)."""

    def estimate(self, settings: Settings) -> dict[str, float]:
        """Rough seconds per stage, used for the ETA before a stage has any pace.

        Keys are stage names. Missing keys are fine; the runner falls back to
        stage weights. Also used to scale the first ETA before any job has run.
        """

    def run(
        self,
        job: Job,
        images: dict[str, Image.Image],
        settings: Settings,
        report: ReportFn,
        cancelled: CancelledFn,
    ) -> EngineResult:
        """Generate the mesh.

        ``images`` has ``front`` always, plus any of ``back``, ``left``,
        ``right`` in multi mode. Images are RGB or RGBA PIL images, already
        validated. Use ``job.seed`` (never ``settings.seed``).
        Raise ``Cancelled`` when ``cancelled()`` turns True, ``EngineError`` for
        problems the user can fix (for example CUDA out of memory: suggest a
        lower octree resolution).
        """
