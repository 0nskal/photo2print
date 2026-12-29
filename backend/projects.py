"""Designs on disk, their versions, and the worker that talks to the engine.

One folder per design in ``config.DATA_DIR``::

    <id>/project.json     title, settings, list of versions
    <id>/photo0.jpg ...   what the user sent
    <id>/imported.npz     mesh from the user's own file, if any
    <id>/v3/              script, report, preview and downloads of version 3

The worker runs one design at a time. Whoever watches a design polls
``Project.tick`` and re-reads ``Project.view()``, so nobody builds up a backlog.
"""

from __future__ import annotations

import ast
import json
import logging
import re
import shutil
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from . import config, mesh, sandbox
from .engines import EngineChoice
from .engines.base import Cancelled, EngineError, Settings, Task

log = logging.getLogger("unflat")
ID = re.compile(r"^[0-9a-f]{12}$")


class ProjectError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


@dataclass
class Order:
    """What the worker still has to do for a design."""

    change: str = ""
    spots: list[dict] = field(default_factory=list)
    base: int | None = None  # version to start from; None = make the first one


@dataclass
class Project:
    id: str
    dir: Path
    settings: Settings
    created: float
    title: str = ""
    photos: int = 0
    imported: bool = False
    versions: list[dict] = field(default_factory=list)
    run: dict | None = None  # live state while queued or running, or the last error
    tick: int = 0
    cancel: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def busy(self) -> bool:
        return bool(self.run and self.run["state"] in ("queued", "running"))

    def save(self) -> None:
        data = {k: getattr(self, k) for k in ("id", "created", "title", "photos", "imported", "versions")}
        tmp = self.dir / "project.tmp"
        tmp.write_text(json.dumps({**data, "settings": asdict(self.settings)}, ensure_ascii=False), "utf-8")
        tmp.replace(self.dir / "project.json")

    def version(self, n: int) -> dict:
        for v in self.versions:
            if v["n"] == n:
                return v
        raise ProjectError(404, "no_version", "This version does not exist.")

    def folder(self, n: int) -> Path:
        return self.dir / f"v{self.version(n)['n']}"

    def view(self) -> dict:
        return {
            "id": self.id, "title": self.title, "created": self.created, "photos": self.photos, "imported": self.imported,
            "settings": asdict(self.settings), "versions": self.versions, "run": self.run,
        }  # fmt: skip

    def card(self) -> dict:
        last = self.versions[-1] if self.versions else None
        return {
            "id": self.id, "title": self.title, "created": self.created, "photos": self.photos, "busy": self.busy,
            "version": last and {"n": last["n"], "rev": last["rev"], "dims": last["report"]["dims"]},
        }  # fmt: skip


class Projects:
    def __init__(self, choice: EngineChoice) -> None:
        self.choice = choice
        self.items: dict[str, Project] = {}
        self._queue: list[tuple[Project, Order]] = []
        self._cv = threading.Condition()
        self._stop = False
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._load()
        threading.Thread(target=self._loop, name="unflat-worker", daemon=True).start()

    # -- used by the API -----------------------------------------------------------
    def get(self, pid: str) -> Project:
        if pid not in self.items:
            raise ProjectError(404, "no_project", "This design does not exist.")
        return self.items[pid]

    def cards(self) -> list[dict]:
        return [p.card() for p in sorted(self.items.values(), key=lambda p: -p.created)]

    def create(self, settings: Settings, photos: list[bytes], model: tuple | None = None, title: str = "") -> Project:
        pid = uuid.uuid4().hex[:12]
        p = Project(pid, config.DATA_DIR / pid, settings, time.time(), title, len(photos), model is not None)
        p.dir.mkdir(parents=True)
        for i, data in enumerate(photos):
            (p.dir / f"photo{i}.jpg").write_bytes(data)
        if model:
            np.savez(p.dir / "imported.npz", v=model[0], f=model[1])
            source = f"title({title!r})\npart({title!r}, imported, '#c9ced6')\nphoto_view(35, 20)\n"
            try:
                self._quick(p, source, {"kind": "import", "note": "", "request": ""})
            except ProjectError:
                shutil.rmtree(p.dir, ignore_errors=True)
                raise
        p.save()
        self.items[pid] = p
        if not model:
            self._enqueue(p, Order())
        return p

    def change(self, p: Project, order: Order) -> None:
        p.version(order.base)
        self._enqueue(p, order)

    def stop(self, p: Project) -> None:
        with self._cv:
            p.cancel.set()
            for entry in [e for e in self._queue if e[0] is p]:
                self._queue.remove(entry)
                self._set_run(p, None if p.versions else {"state": "error", "code": "cancelled"})
            self._announce()

    def delete(self, p: Project) -> None:
        if p.busy:
            raise ProjectError(409, "busy", "Claude is still working on this design.")
        self.items.pop(p.id, None)
        shutil.rmtree(p.dir, ignore_errors=True)

    def rename(self, p: Project, title: str) -> None:
        p.title = title
        p.save()
        p.tick += 1

    def tune(self, p: Project, n: int, values: dict[str, float]) -> dict:
        """Move the sliders: rewrite the numbers in the script and build again, no Claude."""
        source = set_params((p.folder(n) / "model.py").read_text("utf-8"), p.version(n)["report"]["params"], values)
        return self._quick(p, source, {"kind": "tune", "note": "", "request": "", "base": n})

    def shape(self, p: Project, n: int, line: str, label: str) -> dict:
        source = (p.folder(n) / "model.py").read_text("utf-8").rstrip() + "\n" + line + "\n"
        return self._quick(p, source, {"kind": "shape", "note": "", "request": label, "base": n})

    def close(self) -> None:
        with self._cv:
            self._stop = True
            for p in self.items.values():
                p.cancel.set()
            self._cv.notify_all()

    # -- internals ----------------------------------------------------------------
    def _load(self) -> None:
        for file in config.DATA_DIR.glob("*/project.json"):
            try:
                d = json.loads(file.read_text("utf-8"))
                if ID.match(d["id"]) and file.parent.name == d["id"]:
                    p = Project(**{**d, "settings": Settings(**d["settings"]), "dir": file.parent})
                    if not p.versions:
                        p.run = {"state": "error", "code": "interrupted"}
                    self.items[p.id] = p
            except (ValueError, KeyError, TypeError, OSError):
                log.warning("Skipping unreadable design %s", file.parent.name)

    def _set_run(self, p: Project, run: dict | None) -> None:
        p.run = run
        p.tick += 1

    def _announce(self) -> None:
        for i, (p, _) in enumerate(self._queue):
            self._set_run(p, {"state": "queued", "ahead": i + sum(q.run is not None and q.run["state"] == "running" for q in self.items.values())})

    def _enqueue(self, p: Project, order: Order) -> None:
        with self._cv:
            if p.busy:
                raise ProjectError(409, "busy", "Claude is still working on this design.")
            p.cancel.clear()
            self._queue.append((p, order))
            self._announce()
            self._cv.notify_all()

    def _add(self, p: Project, build: sandbox.Build, info: dict) -> dict:
        """Turn a finished build folder into the next version."""
        with p.lock:
            last = p.versions[-1] if p.versions else None
            # dragging sliders would flood the history, so a tune replaces the tune it started from
            again = info["kind"] == "tune" and last and last["kind"] == "tune" and last["n"] == info.get("base")
            n = last["n"] if again else (last["n"] + 1 if last else 1)
            target = p.dir / f"v{n}"
            if build.dir != target:
                shutil.rmtree(target, ignore_errors=True)
                build.dir.rename(target)
                build.dir = target
            if not (target / "model.glb").exists():
                mesh.write_glb(build)
            entry = {**info, "n": n, "rev": uuid.uuid4().hex[:6], "created": time.time(), "report": build.report}
            if again:
                entry["base"] = last.get("base")
                p.versions[-1] = entry
            else:
                p.versions.append(entry)
            p.title = p.title or build.report.get("title") or build.report["parts"][0]["name"]
            p.save()
            p.tick += 1
            return entry

    def _quick(self, p: Project, source: str, info: dict) -> dict:
        if p.busy:
            raise ProjectError(409, "busy", "Claude is still working on this design.")
        tmp = p.dir / f"tmp-{uuid.uuid4().hex[:8]}"
        build = sandbox.build(source, tmp, imported=self._imported(p))
        if not build.ok:
            shutil.rmtree(tmp, ignore_errors=True)
            raise ProjectError(422, "build_failed", build.error)
        return self._add(p, build, info)

    @staticmethod
    def _imported(p: Project) -> Path | None:
        return p.dir / "imported.npz" if p.imported else None

    def _loop(self) -> None:
        while True:
            with self._cv:
                while not self._queue and not self._stop:
                    self._cv.wait()
                if self._stop:
                    return
                p, order = self._queue.pop(0)
                self._set_run(p, {"state": "running", "stage": "look", "check": 0, "checks": 0, "notes": [], "started": time.time()})
                self._announce()
            try:
                self._work(p, order)
            except Exception:  # never let the worker die
                log.exception("Design %s crashed", p.id)
                self._set_run(p, {"state": "error", "code": "internal"})
            finally:
                shutil.rmtree(p.dir / "run", ignore_errors=True)

    def _work(self, p: Project, order: Order) -> None:
        draft: dict = {}
        started = time.time()

        def report(event: dict) -> None:
            run = {**p.run, **{k: event[k] for k in ("stage", "check", "checks") if k in event}, "lines": event.get("lines", 0)}
            if event.get("note"):
                run["notes"] = [*run["notes"], event["note"]]
                draft["note"] = event["note"] if event.get("draft") else draft.get("note", event["note"])
            if event.get("draft"):
                draft["build"] = event["draft"]
                mesh.write_glb(draft["build"])
                run["draft"] = {"file": draft["build"].dir.name, "report": draft["build"].report}
            self._set_run(p, run)

        task = Task(
            photos=[(p.dir / f"photo{i}.jpg").read_bytes() for i in range(p.photos)],
            settings=p.settings, dir=p.dir / "run", change=order.change, spots=order.spots, imported=self._imported(p),
            previous=sandbox.Build.load(p.folder(order.base)) if order.base else None,
        )  # fmt: skip
        problem, usage = None, {}
        try:
            result = self.choice.engine.run(task, report, p.cancel.is_set)
            build, usage = result.build, result.usage
        except Cancelled:
            build, problem = draft.get("build"), {"state": "error", "code": "cancelled"}
        except EngineError as exc:
            build, problem = draft.get("build"), {"state": "error", "code": exc.code, "message": exc.message}
        if build:  # stopping halfway keeps the last model that was finished
            # a first model is introduced by its first note and its last correction
            told = [draft.get("note", "")] if order.base else [*p.run["notes"][:1], draft.get("note", "")]
            info = {"kind": "change" if order.base else "first", "note": "\n".join(dict.fromkeys(filter(None, told))), "request": order.change, "usage": usage}
            self._add(p, build, {**info, "seconds": round(time.time() - started), "base": order.base})
            if problem and problem["code"] == "cancelled":
                problem = None
        elif problem and problem["code"] == "cancelled" and p.versions:
            problem = None
        self._set_run(p, problem)


def set_params(source: str, params: list[dict], values: dict[str, float]) -> str:
    """Replace the second argument of ``param("name", value, ...)`` calls."""
    known = {q["name"]: q for q in params}
    lines = source.split("\n")
    spots = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "param" and len(node.args) >= 2):
            continue
        name = node.args[0].value if isinstance(node.args[0], ast.Constant) else None
        if name in values and name in known:
            q = known[name]
            v = min(q["hi"], max(q["lo"], float(values[name])))
            spots.append((node.args[1], str(round(v)) if q["whole"] else f"{v:g}"))
    if len({id(s[0]) for s in spots}) < len(set(values) & set(known)) or set(values) - set(known):
        raise ProjectError(422, "bad_param", "This size cannot be changed with a slider.")
    for node, text in sorted(spots, key=lambda s: (-s[0].lineno, -s[0].col_offset)):
        if node.lineno != node.end_lineno:
            raise ProjectError(422, "bad_param", "This size cannot be changed with a slider.")
        raw = lines[node.lineno - 1].encode()  # ast counts bytes
        lines[node.lineno - 1] = (raw[: node.col_offset] + text.encode() + raw[node.end_col_offset :]).decode()
    return "\n".join(lines)
