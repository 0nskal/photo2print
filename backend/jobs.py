"""Job queue: one job at a time, a worker thread, the latest event per job.

The API layer only talks to ``JobManager``. Subscribers (the SSE endpoint)
poll ``Job.version`` and send ``Job.latest`` when it changes, so a slow or
reconnecting client never builds up a backlog: it just sees the newest state.
"""

from __future__ import annotations

import logging
import random
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from . import config, mesh
from .engines.base import Cancelled, EngineError, Job as EngineJob, Settings
from .progress import PaceMemory, ProgressTracker

log = logging.getLogger("photo2print")

TERMINAL = {"done", "error"}


@dataclass
class Job:
    id: str
    settings: Settings
    seed: int
    images: dict[str, Image.Image]
    dir: Path
    created: float = field(default_factory=time.time)
    status: str = "queued"  # queued | running | done | error | cancelled
    cancel: threading.Event = field(default_factory=threading.Event)
    latest: dict = field(default_factory=dict)
    version: int = 0
    files: dict[str, str] = field(default_factory=dict)  # "stl" -> "model.stl"

    @property
    def finished(self) -> bool:
        return self.latest.get("stage") in TERMINAL


def purge_data_dir() -> None:
    """Remove job folders left over from a previous run (called once at server start)."""
    if config.DATA_DIR.is_dir():
        for old in config.DATA_DIR.iterdir():
            shutil.rmtree(old, ignore_errors=True)


class JobManager:
    def __init__(self, choice) -> None:
        from .engines.mock import MockEngine

        self.choice = choice
        self.engine = choice.engine
        self._mock = self.engine if self.engine.name == "mock" else MockEngine()
        self.jobs: dict[str, Job] = {}
        self._pending: list[Job] = []
        self._cv = threading.Condition()
        self._pace: dict[str, PaceMemory] = {}
        self._stop = False
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._worker = threading.Thread(target=self._loop, name="p2p-worker", daemon=True)
        self._worker.start()

    # -- API used by the HTTP layer -------------------------------------------------
    def submit(self, settings: Settings, images: dict[str, Image.Image]) -> Job:
        seed = settings.seed if settings.seed >= 0 else random.randint(0, config.SEED_MAX)
        job_id = uuid.uuid4().hex[:12]
        job = Job(job_id, settings, seed, images, config.DATA_DIR / job_id)
        with self._cv:
            self.jobs[job_id] = job
            self._pending.append(job)
            self._publish_queue_locked()
            self._cv.notify_all()
        return job

    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)

    def cancel(self, job: Job) -> None:
        with self._cv:
            if job.finished:
                return
            job.cancel.set()
            if job in self._pending:  # not started: finish it right here
                self._pending.remove(job)
                self._publish(job, self._error_event(job, "cancelled", "Cancelled."))
                job.images = {}
                self._publish_queue_locked()

    def shutdown(self) -> None:
        with self._cv:
            self._stop = True
            for job in list(self._pending):
                job.cancel.set()
            self._cv.notify_all()

    def health(self) -> dict:
        h = self.engine.health()
        return {
            "engine": self.engine.name,
            "ready": bool(h.get("ready")),
            "gpu": h.get("gpu"),
            "models": h.get("models", {}),
            "detail": h.get("detail"),
            "requested": self.choice.requested,
            "fallback_reason": self.choice.fallback_reason,
            "max_upload_mb": config.MAX_UPLOAD_MB,
        }

    # -- internals ---------------------------------------------------------------
    def _publish(self, job: Job, event: dict) -> None:
        job.latest = event
        job.version += 1
        if event.get("stage") == "done":
            job.status = "done"
        elif event.get("stage") == "error":
            job.status = "cancelled" if event.get("code") == "cancelled" else "error"

    def _publish_queue_locked(self) -> None:
        for i, job in enumerate(self._pending):
            ahead = i + (1 if self._running() else 0)
            self._publish(
                job,
                {
                    "stage": "queued",
                    "progress": 0.0,
                    "stage_progress": 0.0,
                    "eta_s": None,
                    "message": f"Waiting in the queue, {ahead} job(s) ahead" if ahead else "Starting",
                    "queue_position": ahead,
                    "stages": [],
                },
            )

    def _running(self) -> bool:
        return any(j.status == "running" for j in self.jobs.values())

    @staticmethod
    def _error_event(job: Job, code: str, message: str) -> dict:
        return {
            "stage": "error",
            "code": code,
            "progress": job.latest.get("progress", 0.0),
            "stage_progress": 0.0,
            "eta_s": None,
            "message": message,
        }

    def _loop(self) -> None:
        while True:
            with self._cv:
                while not self._pending and not self._stop:
                    self._cv.wait()
                if self._stop:
                    return
                job = self._pending.pop(0)
                job.status = "running"
                self._publish_queue_locked()
            try:
                self._run(job)
            except Exception:  # never let the worker die
                log.exception("Job %s crashed", job.id)
                self._publish(job, self._error_event(job, "internal", "Something went wrong inside the app."))
            finally:
                job.images = {}  # photos are not needed once the job ended
                self._prune()

    def _prune(self) -> None:
        with self._cv:
            done = [j for j in self.jobs.values() if j.finished]
            done.sort(key=lambda j: j.created)
            for old in done[: max(0, len(done) - config.KEEP_JOBS)]:
                shutil.rmtree(old.dir, ignore_errors=True)
                self.jobs.pop(old.id, None)

    def _run(self, job: Job) -> None:
        s = job.settings
        engine = self._mock if s.demo else self.engine
        t0 = time.monotonic()
        plan = (["background"] if s.remove_bg else []) + (["loading_model"] if engine.will_load_model(s) else [])
        plan += ["diffusion", "decoding", "postprocess"]
        pace = self._pace.setdefault(engine.name, PaceMemory())
        tracker = ProgressTracker(plan, engine.estimate(s), pace)
        last = {"t": 0.0, "stage": None}

        def emit(stage: str, sp: float, message: str, detail: dict | None, force: bool = False) -> None:
            now = time.monotonic()
            tracker.update(stage, sp, now)
            if not force and stage == last["stage"] and now - last["t"] < 0.1 and sp < 1.0:
                return
            last.update(t=now, stage=stage)
            self._publish(
                job,
                {
                    "stage": stage,
                    "progress": round(tracker.progress, 4),
                    "stage_progress": round(tracker.stage_progress, 4),
                    "eta_s": tracker.eta(now),
                    "message": message,
                    "detail": detail or {},
                    "stages": list(tracker.plan),
                },
            )

        def report(stage, stage_progress, message="", detail=None):
            emit(stage, stage_progress, message, detail)

        try:
            result = engine.run(EngineJob(job.id, s, job.seed), job.images, s, report, job.cancel.is_set)
            if job.cancel.is_set():
                raise Cancelled()
            tracker.finish_stage(time.monotonic())
            emit("postprocess", 0.0, "Preparing the mesh", None, force=True)
            stats = mesh.postprocess(
                result.mesh,
                s.max_faces,
                s.target_mm,
                job.dir,
                report=lambda p, msg: emit("postprocess", p, msg, None),
            )
            if job.cancel.is_set():
                raise Cancelled()
        except Cancelled:
            self._publish(job, self._error_event(job, "cancelled", "Cancelled."))
            return
        except EngineError as exc:
            self._publish(job, self._error_event(job, exc.code, exc.message))
            return

        job.files = {"stl": "model.stl", "glb": "model.glb", "obj": "model.obj"}
        self._publish(
            job,
            {
                "stage": "done",
                "progress": 1.0,
                "stage_progress": 1.0,
                "eta_s": 0,
                "message": "Done",
                "stages": list(tracker.plan),
                "stats": {
                    "faces": stats.faces,
                    "raw_faces": stats.raw_faces,
                    "watertight": stats.watertight,
                    "dims": stats.dims,
                    "dims_unit": stats.dims_unit,
                    "time_s": round(time.monotonic() - t0, 1),
                    "seed": job.seed,
                },
                "files": {k: f"/api/jobs/{job.id}/files/{v}" for k, v in job.files.items()},
                "sizes": {k: (job.dir / v).stat().st_size for k, v in job.files.items()},
                "engine": engine.name,
            },
        )
