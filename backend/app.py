"""HTTP API. See the README for the contract; the heavy lifting is in jobs.py."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import io
import json
import logging

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError

from . import __version__, config
from .engines import EngineChoice, load_engine
from .engines.base import VIEWS, Settings
from .jobs import JobManager

log = logging.getLogger("photo2print")

MEDIA = {".stl": "model/stl", ".glb": "model/gltf-binary", ".obj": "text/plain; charset=utf-8"}


def fail(status: int, code: str, message: str, **extra) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": message, **extra})


# -- validation ------------------------------------------------------------------

def parse_settings(raw: str | None) -> Settings:
    try:
        data = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        raise fail(422, "bad_settings", "The settings field is not valid JSON.")
    if not isinstance(data, dict):
        raise fail(422, "bad_settings", "The settings field must be a JSON object.")

    known = {"mode", "steps", "guidance", "octree_resolution", "seed", "remove_bg", "max_faces", "target_mm", "demo"}
    unknown = set(data) - known
    if unknown:
        raise fail(422, "bad_settings", f"Unknown setting: {sorted(unknown)[0]}.", field=sorted(unknown)[0])

    def number(name: str, kind: type, default):
        v = data.get(name, default)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise fail(422, "bad_setting", f"{name} must be a number.", field=name)
        if kind is int and int(v) != v:
            raise fail(422, "bad_setting", f"{name} must be a whole number.", field=name)
        return kind(v)

    def in_range(name: str, v, lo, hi):
        if not lo <= v <= hi:
            raise fail(422, "out_of_range", f"{name} must be between {lo} and {hi}.", field=name, min=lo, max=hi)
        return v

    mode = data.get("mode", "single")
    if mode not in ("single", "multi"):
        raise fail(422, "bad_setting", "mode must be 'single' or 'multi'.", field="mode")
    for name in ("remove_bg", "demo"):
        if name in data and not isinstance(data[name], bool):
            raise fail(422, "bad_setting", f"{name} must be true or false.", field=name)

    steps = in_range("steps", number("steps", int, 50), *config.RANGES["steps"])
    guidance = in_range("guidance", number("guidance", float, 5.0), *config.RANGES["guidance"])
    target = in_range("target_mm", number("target_mm", float, 0.0), *config.RANGES["target_mm"])
    seed = in_range("seed", number("seed", int, -1), -1, config.SEED_MAX)

    octree = number("octree_resolution", int, 256)
    if octree not in config.OCTREE_VALUES:
        raise fail(422, "out_of_range", f"octree_resolution must be one of {list(config.OCTREE_VALUES)}.", field="octree_resolution")

    max_faces = number("max_faces", int, 200_000)
    if max_faces != 0:
        in_range("max_faces", max_faces, *config.MAX_FACES_RANGE)

    return Settings(
        mode=mode,
        steps=steps,
        guidance=guidance,
        octree_resolution=octree,
        seed=seed,
        remove_bg=data.get("remove_bg", True),
        max_faces=max_faces,
        target_mm=target,
        demo=data.get("demo", False),
    )


async def read_image(view: str, upload: UploadFile) -> Image.Image:
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    buf = bytearray()
    while chunk := await upload.read(1024 * 1024):
        buf += chunk
        if len(buf) > limit:
            raise fail(413, "file_too_large", f"The {view} photo is larger than {config.MAX_UPLOAD_MB} MB.", field=view, limit_mb=config.MAX_UPLOAD_MB)
    if not buf:
        raise fail(422, "empty_file", f"The {view} file is empty.", field=view)
    try:
        img = Image.open(io.BytesIO(buf))
        fmt = img.format
        if fmt not in config.ALLOWED_FORMATS:
            raise fail(415, "bad_format", f"The {view} file is {fmt}. Use PNG, JPG or WebP.", field=view)
        img.load()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise fail(415, "bad_format", f"The {view} file is not an image I can read. Use PNG, JPG or WebP.", field=view)

    img = ImageOps.exif_transpose(img)
    if min(img.size) < config.MIN_SIDE_PX:
        raise fail(422, "too_small", f"The {view} photo is too small (minimum {config.MIN_SIDE_PX} px on the short side).", field=view)
    if max(img.size) > config.MAX_SIDE_PX:
        img.thumbnail((config.MAX_SIDE_PX, config.MAX_SIDE_PX), Image.LANCZOS)
    has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    return img.convert("RGBA" if has_alpha else "RGB")


# -- app ---------------------------------------------------------------------------

def create_app(choice: EngineChoice | None = None) -> FastAPI:
    choice = choice or load_engine()
    manager = JobManager(choice)

    @asynccontextmanager
    async def lifespan(_app):
        yield
        manager.shutdown()

    app = FastAPI(title="Photo2Print", version=__version__, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.manager = manager

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        # The server is bound to 127.0.0.1; this also blocks DNS-rebinding from web pages.
        host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]").lower()
        if host not in ("127.0.0.1", "localhost", "::1", "testserver"):
            return JSONResponse({"detail": {"code": "bad_host", "message": "Open the app at http://127.0.0.1."}}, status_code=403)
        response = await call_next(request)
        if not request.url.path.startswith("/api/jobs/") or request.url.path.endswith("/events"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/api/health")
    def health():
        return {**manager.health(), "version": __version__}

    @app.post("/api/jobs")
    async def create_job(
        front: UploadFile | None = File(None),
        back: UploadFile | None = File(None),
        left: UploadFile | None = File(None),
        right: UploadFile | None = File(None),
        settings: str | None = Form(None),
    ):
        cfg = parse_settings(settings)
        if front is None:
            raise fail(422, "front_missing", "The front photo is required.", field="front")
        uploads = {"front": front, "back": back, "left": left, "right": right}
        wanted = VIEWS if cfg.mode == "multi" else ("front",)
        images = {}
        for view in wanted:
            if uploads[view] is not None:
                images[view] = await read_image(view, uploads[view])
        job = manager.submit(cfg, images)
        return {"job_id": job.id}

    def find(job_id: str):
        job = manager.get(job_id)
        if job is None:
            raise fail(404, "job_not_found", "This job does not exist (any more).")
        return job

    @app.get("/api/jobs/{job_id}/events")
    async def events(job_id: str, request: Request):
        job = find(job_id)

        async def stream():
            seen = -1
            idle = 0
            while True:
                if job.version != seen:
                    seen = job.version
                    event = job.latest
                    yield f"data: {json.dumps(event)}\n\n"
                    idle = 0
                    if event.get("stage") in ("done", "error"):
                        return
                else:
                    idle += 1
                    if idle % 150 == 0:
                        yield ": keep-alive\n\n"
                if await request.is_disconnected():
                    return
                await asyncio.sleep(0.1)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/jobs/{job_id}/files/{name}")
    def get_file(job_id: str, name: str, download: int = 0):
        job = find(job_id)
        if name not in job.files.values():
            raise fail(404, "file_not_found", "No such file for this job.")
        path = job.dir / name
        if not path.is_file():
            raise fail(404, "file_not_found", "The file is gone.")
        suffix = path.suffix
        return FileResponse(
            path,
            media_type=MEDIA.get(suffix, "application/octet-stream"),
            filename=f"photo2print-{job.id}{suffix}" if download else None,
            headers={"Cache-Control": "private, max-age=3600"},
        )

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel(job_id: str):
        job = find(job_id)
        manager.cancel(job)
        return {"ok": True}

    if config.FRONTEND_DIR.is_dir():
        app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
    return app
