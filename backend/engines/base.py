"""What an engine is.

An engine turns photos into a modelling script, runs it through
``backend/sandbox.py`` and hands back the finished build. Queueing, events and
cancelling live in ``backend/projects.py``, file export in ``backend/mesh.py``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal, Protocol

from ..sandbox import Build

Quality = Literal["draft", "standard", "fine"]
# How many times the model is compared with the photo after the first version.
CHECKS: dict[str, int] = {"draft": 0, "standard": 2, "fine": 4}


class Cancelled(Exception):
    """Raised inside ``Engine.run`` once ``cancelled()`` returned True."""


class EngineError(Exception):
    """A failure the user can act on. ``code`` picks the text the UI shows."""

    def __init__(self, message: str, code: str = "engine_error"):
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class Settings:
    quality: Quality = "standard"
    size_mm: float = 0.0  # longest side; 0 = Claude estimates the real size
    note: str = ""  # what the object is, what must fit, what to leave out
    lang: Literal["pl", "en"] = "en"  # language of the notes shown in the UI


@dataclass
class Task:
    photos: list[bytes]  # JPEG, the first one is the main view; empty when only a description was given
    settings: Settings
    dir: Path
    previous: Build | None = None  # set when the user asked to change a finished model
    change: str = ""
    spots: list[dict] = field(default_factory=list)  # places the user pointed at: part, at, normal
    imported: Path | None = None  # mesh loaded from the user's own file


@dataclass
class Result:
    build: Build
    usage: dict = field(default_factory=dict)


# report(event): {"stage": "look" | "build" | "check" | "fix", ...}. ``draft``
# carries a Build the UI can already show, ``note`` a sentence from Claude.
Report = Callable[[dict], None]


class Engine(Protocol):
    name: str  # "api" | "claude-code" | "demo"

    def run(self, task: Task, report: Report, cancelled: Callable[[], bool]) -> Result: ...
