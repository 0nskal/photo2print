"""HTTP API. The work happens in projects.py."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import math
import re
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote, urlsplit

from fastapi import Body, FastAPI, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError

from . import __version__, config, keys, mesh, stress
from .engines import EngineChoice, load_engine
from .engines.base import CHECKS, EngineError, Settings
from .engines.claude import try_key
from .projects import Order, Project, ProjectError, Projects
from .sandbox import Build

log = logging.getLogger("unflat")
MEDIA = {".glb": "model/gltf-binary", ".png": "image/png", ".stl": "model/stl", ".3mf": "model/3mf", ".obj": "text/plain", ".py": "text/x-python"}


def bad(code: str, message: str, status: int = 422) -> ProjectError:
    return ProjectError(status, code, message)


# -- checking what comes in -------------------------------------------------------------

def text_of(value, name: str, limit: int = config.MAX_TEXT) -> str:
    if not isinstance(value, str):
        raise bad("bad_request", f"{name} must be text.")
    if len(value) > limit:
        raise bad("too_much_text", f"{name} may have {limit} characters at most.")
    return value.strip()


def number(value, name: str, lo: float, hi: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not lo <= value <= hi:
        raise bad("out_of_range", f"{name} must be a number between {lo:g} and {hi:g}.")
    return float(value)


def vector(value, name: str) -> list[float]:
    if not isinstance(value, list) or len(value) != 3:
        raise bad("bad_request", f"{name} must be [x, y, z].")
    return [number(v, name, -5000, 5000) for v in value]


def one_of(value, name: str, allowed) -> str:
    if value not in allowed:
        raise bad("bad_request", f"{name} must be one of: {', '.join(allowed)}.")
    return value


def parse_settings(raw: str) -> Settings:
    try:
        data = json.loads(raw or "{}")
        assert isinstance(data, dict)
    except (ValueError, AssertionError):
        raise bad("bad_request", "settings must be a JSON object.") from None
    return Settings(
        quality=one_of(data.get("quality", "standard"), "quality", CHECKS),
        size_mm=number(data.get("size_mm", 0), "size_mm", 0, config.MAX_SIZE_MM),
        note=text_of(data.get("note", ""), "note"),
        lang=one_of(data.get("lang", "en"), "lang", ("pl", "en")),
    )


async def read_limited(upload: UploadFile, limit_mb: int) -> bytes:
    buf = bytearray()
    while chunk := await upload.read(1024 * 1024):
        buf += chunk
        if len(buf) > limit_mb * 1024 * 1024:
            raise bad("file_too_large", f"The file is larger than {limit_mb} MB.", 413)
    return bytes(buf)


def to_jpeg(raw: bytes) -> bytes:
    """Upright, on white, scaled down. Re-encoding also drops GPS and other metadata."""
    try:
        img = Image.open(io.BytesIO(raw))
        if img.format not in config.PHOTO_FORMATS:
            raise bad("bad_photo", "Use a PNG, JPG or WebP photo.", 415)
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise bad("bad_photo", "This file is not a photo I can read. Use PNG, JPG or WebP.", 415) from None
    img = ImageOps.exif_transpose(img)
    if min(img.size) < config.MIN_SIDE_PX:
        raise bad("photo_too_small", f"The photo needs at least {config.MIN_SIDE_PX} px on the short side.")
    img.thumbnail((config.MAX_SIDE_PX,) * 2, Image.LANCZOS)
    if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:
        img = img.convert("RGBA")
        img = Image.alpha_composite(Image.new("RGBA", img.size, "white"), img)
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=90)
    return out.getvalue()


def shape_line(data: dict, count: int, lang: str) -> tuple[str, str]:
    """One line of script for a shape the user placed by hand -> (line, label)."""
    kind = one_of(data.get("shape"), "shape", ("cylinder", "box", "sphere"))
    op = one_of(data.get("op"), "op", ("add", "cut"))
    at, normal = vector(data.get("at"), "at"), vector(data.get("normal"), "normal")
    a, depth = number(data.get("size"), "size", 0.4, 500), number(data.get("depth"), "depth", 0.4, 500)
    # a bit of overlap: an added shape has to grow into the body, a cut has to break the surface
    below, above = (min(1.0, depth / 2), depth) if op == "add" else (depth, 1.0)
    if kind == "sphere":
        solid, label = f"sphere({a / 2:g})", f"ø{a:g} mm"
    elif kind == "box":
        solid, label = f"box({a:g}, {a:g}, {below + above:g}).translate([0, 0, {-below:g}])", f"{a:g} × {a:g} × {depth:g} mm"
    else:
        solid, label = f"cylinder({a / 2:g}, {below + above:g}).translate([0, 0, {-below:g}])", f"ø{a:g} × {depth:g} mm"
    placed = f"place({solid}, {[round(v, 3) for v in at]}, {[round(v, 4) for v in normal]})"
    if op == "cut":
        return f"cut({placed})", label
    color, piece = data.get("color", "#c9ced6"), text_of(data.get("piece", "main"), "piece", 40)
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(color)):
        raise bad("bad_request", "color must look like #aabbcc.")
    name = f"{'Kształt' if lang == 'pl' else 'Shape'} {count}"
    return f"part({name!r}, {placed}, {color!r}, piece={piece!r})", label


# -- app ------------------------------------------------------------------------------------

def create_app(choice: EngineChoice | None = None, updates=None, restart=None, show=None) -> FastAPI:
    """``updates``, ``restart`` and ``show`` come from the installed app, see unflat/desktop.py."""
    projects = Projects(choice or load_engine())

    @asynccontextmanager
    async def lifespan(_app):
        yield
        projects.close()

    app = FastAPI(title="Unflat", version=__version__, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.projects = projects

    @app.exception_handler(ProjectError)
    async def on_error(_request, exc: ProjectError):
        return JSONResponse({"code": exc.code, "message": exc.message}, status_code=exc.status)

    @app.middleware("http")
    async def own_pages_only(request: Request, call_next):
        # Blocks DNS rebinding and forms on other web pages that post to this computer.
        def allowed(host: str) -> bool:
            return (urlsplit("//" + host).hostname or "") in config.HOSTS

        origin = request.headers.get("origin")
        if not allowed(request.headers.get("host") or "") or (origin and not allowed(urlsplit(origin).netloc)):
            return JSONResponse({"code": "bad_host", "message": "Open the app at http://127.0.0.1."}, status_code=403)
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-cache")
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/api/state")
    def state():
        return {
            "version": __version__, "engine": projects.choice.engine.name, "problem": projects.choice.problem,
            "own_key": bool(keys.stored()), "update": updates.ready if updates else None,
            "max_photos": config.MAX_PHOTOS, "max_upload_mb": config.MAX_UPLOAD_MB, "projects": projects.cards(),
        }  # fmt: skip

    @app.post("/api/key")
    def connect(data: dict = Body(...)):
        key = text_of(data.get("key"), "key", 300)
        if not key:
            raise bad("nothing_given", "Paste the key first.")
        try:
            try_key(key)
            keys.save(key)
        except EngineError as exc:
            raise bad(exc.code, exc.message) from None
        except keys.NoVault:
            raise bad("no_vault", "This system has no password store. Set ANTHROPIC_API_KEY instead.") from None
        projects.choice = load_engine()
        return state()

    @app.delete("/api/key")
    def disconnect():
        keys.forget()
        projects.choice = load_engine()
        return state()

    @app.post("/api/update")
    def update():
        if not (restart and updates and updates.ready):
            raise bad("no_file", "No update is waiting.", 404)
        threading.Timer(0.3, restart).start()  # let the answer out first
        return {"ok": True}

    @app.post("/api/show")
    def bring_forward():
        if show:
            show()
        return {"ok": True}

    @app.post("/api/projects")
    async def create(photos: list[UploadFile] = File([]), model: UploadFile | None = File(None), settings: str = Form("{}")):
        cfg = parse_settings(settings)
        if model is not None:
            stem, suffix = Path(model.filename or "model").stem[:60] or "Model", Path(model.filename or "").suffix.lower()
            if suffix not in config.MODEL_FORMATS:
                raise bad("bad_model", "Use an STL, 3MF or OBJ file.", 415)
            raw = await read_limited(model, config.MAX_MODEL_MB)
            try:
                loaded = await run_in_threadpool(mesh.read_model, raw, suffix)
            except mesh.ModelFileError as exc:
                raise bad(str(exc), "This model cannot be opened or is not a closed solid.") from None
            return (await run_in_threadpool(projects.create, cfg, [], loaded, stem)).view()
        if len(photos) > config.MAX_PHOTOS:
            raise bad("too_many_photos", f"{config.MAX_PHOTOS} photos at most.")
        if not photos and not cfg.note:
            raise bad("nothing_given", "Add a photo or describe what you want.")
        jpegs = [await run_in_threadpool(to_jpeg, await read_limited(p, config.MAX_UPLOAD_MB)) for p in photos]
        return projects.create(cfg, jpegs).view()

    @app.get("/api/projects/{pid}")
    def show(pid: str):
        return projects.get(pid).view()

    @app.patch("/api/projects/{pid}")
    def rename(pid: str, data: dict = Body(...)):
        p = projects.get(pid)
        projects.rename(p, text_of(data.get("title"), "title", 60) or p.title)
        return p.view()

    @app.delete("/api/projects/{pid}")
    def delete(pid: str):
        projects.delete(projects.get(pid))
        return {"ok": True}

    @app.post("/api/projects/{pid}/change")
    def change(pid: str, data: dict = Body(...)):
        p = projects.get(pid)
        spots = data.get("spots") or []
        if not isinstance(spots, list) or len(spots) > 8:
            raise bad("bad_request", "spots must be a list of 8 at most.")
        clean = [{"part": text_of(s.get("part", ""), "part", 60), "at": vector(s.get("at"), "at"), "normal": vector(s.get("normal"), "normal")} for s in spots]
        request = text_of(data.get("text"), "text")
        if not request:
            raise bad("nothing_given", "Say what should change.")
        projects.change(p, Order(request, clean, int(number(data.get("version"), "version", 1, 1e6))))
        return p.view()

    @app.post("/api/projects/{pid}/retry")
    def retry(pid: str):
        p = projects.get(pid)
        if p.versions:
            raise bad("bad_request", "This design already has a model.")
        projects._enqueue(p, Order())
        return p.view()

    @app.post("/api/projects/{pid}/tune")
    def tune(pid: str, data: dict = Body(...)):
        p = projects.get(pid)
        values = data.get("values")
        if not isinstance(values, dict) or not values:
            raise bad("bad_request", "values must be an object.")
        projects.tune(p, int(number(data.get("version"), "version", 1, 1e6)), {str(k): number(v, str(k), -1e5, 1e5) for k, v in values.items()})
        return p.view()

    @app.post("/api/projects/{pid}/shape")
    def shape(pid: str, data: dict = Body(...)):
        p = projects.get(pid)
        n = int(number(data.get("version"), "version", 1, 1e6))
        line, label = shape_line(data, sum(v["kind"] == "shape" for v in p.versions) + 1, p.settings.lang)
        projects.shape(p, n, line, ("− " if data["op"] == "cut" else "+ ") + label)
        return p.view()

    @app.post("/api/projects/{pid}/stress")
    def strength(pid: str, data: dict = Body(...)):
        p = projects.get(pid)
        build = Build.load(p.folder(int(number(data.get("version"), "version", 1, 1e6))))
        try:
            return stress.analyse(
                build, text_of(data.get("piece", ""), "piece", 40), vector(data.get("at"), "at"), vector(data.get("direction"), "direction"),
                number(data.get("kg"), "kg", 0.01, 500), one_of(data.get("held"), "held", ("base", "back")),
                one_of(data.get("material"), "material", stress.MATERIALS),
            )  # fmt: skip
        except stress.StressError as exc:
            raise bad(str(exc), "The load cannot be calculated here.") from None

    @app.post("/api/projects/{pid}/stop")
    def stop(pid: str):
        projects.stop(projects.get(pid))
        return {"ok": True}

    @app.get("/api/projects/{pid}/events")
    async def events(pid: str, request: Request):
        p = projects.get(pid)

        async def stream():
            seen, idle = -1, 0
            while not await request.is_disconnected():
                if p.tick != seen:
                    seen, idle = p.tick, 0
                    yield f"data: {json.dumps(p.view())}\n\n"
                    if not p.busy:
                        return
                else:
                    idle += 1
                    if idle % 100 == 0:
                        yield ": still here\n\n"
                await asyncio.sleep(0.15)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    def send(path: Path, name: str | None = None):
        if not path.is_file():
            raise bad("no_file", "This file does not exist.", 404)
        headers = {"Cache-Control": "private, max-age=31536000, immutable"}
        if name:
            headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(name)}"
        return FileResponse(path, media_type=MEDIA.get(path.suffix, "image/jpeg"), headers=headers)

    @app.get("/api/projects/{pid}/photo/{i}")
    def photo(pid: str, i: int):
        return send(projects.get(pid).dir / f"photo{i}.jpg")

    @app.get("/api/projects/{pid}/draft/{name}")
    def draft(pid: str, name: str):
        if not re.fullmatch(r"try\d+", name):
            raise bad("no_file", "This file does not exist.", 404)
        return send(projects.get(pid).dir / "run" / name / "model.glb")

    @app.get("/api/projects/{pid}/v/{n}/{name}")
    def version_file(pid: str, n: int, name: str):
        p = projects.get(pid)
        if name in ("model.glb", "thumb.png"):
            return send(p.folder(n) / name)
        kind = name.removeprefix("print.")
        if name.startswith("print.") and kind in mesh.DOWNLOADS:
            return send(mesh.download(Build.load(p.folder(n)), kind), f"{file_name(p)}-v{n}.{kind}")
        raise bad("no_file", "This file does not exist.", 404)

    def file_name(p: Project) -> str:
        return re.sub(r"[^\w-]+", "-", p.title.lower()).strip("-") or "unflat"

    app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
    return app
