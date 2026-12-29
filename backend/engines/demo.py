"""Demo without Claude: replays a real run that was recorded once.

``backend/demo`` holds the photo, the scripts Claude wrote for it, in order,
and its notes. The scripts are really built, only the thinking is skipped.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .. import sandbox
from .base import Cancelled, EngineError, Report, Result, Task

FOLDER = Path(__file__).resolve().parent.parent / "demo"


def _pause() -> float:
    return float(os.environ.get("UNFLAT_DEMO_SECONDS", "5"))


class DemoEngine:
    name = "demo"

    def run(self, task: Task, report: Report, cancelled) -> Result:
        lang = task.settings.lang
        tape = json.loads((FOLDER / "notes.json").read_text("utf-8"))
        if task.previous:
            raise EngineError("The demo cannot change models.", "demo_only")
        scripts = sorted(FOLDER.glob("v*.py"))
        checks, build = len(scripts) - 1, None
        for i, file in enumerate(scripts):
            source = file.read_text("utf-8")
            for word, other in tape["words"].get(lang, {}).items():
                source = source.replace(word, other)
            count = source.count("\n")
            stage = "check" if i else "look"
            for k in range(20):
                report({"stage": stage, "check": i, "checks": checks, "lines": max(0, (k - 6) * count // 13)})
                time.sleep(_pause() / 20)
                if cancelled():
                    raise Cancelled()
            report({"stage": "build", "check": i, "checks": checks})
            build = sandbox.build(source, task.dir / f"try{i + 1}", cancelled)
            if cancelled():
                raise Cancelled()
            if not build.ok:
                raise EngineError(build.error, "build_failed")
            report({"stage": "build", "check": i, "checks": checks, "note": tape[lang][i], "draft": build})
        return Result(build)
