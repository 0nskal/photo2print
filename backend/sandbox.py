"""Runs a generated modelling script in a separate, limited process."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

RUNNER = Path(__file__).with_name("runner.py")
TIMEOUT_S = 120
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows would flash a console


@dataclass
class Build:
    ok: bool
    error: str = ""
    report: dict = field(default_factory=dict)
    dir: Path | None = None

    @property
    def sheet(self) -> bytes:
        return (self.dir / "sheet.png").read_bytes()

    def arrays(self) -> dict[str, np.ndarray]:
        """``p<i>_v/_n/_f`` parts as assembled, ``s<i>_v/_f`` pieces as printed."""
        with np.load(self.dir / "model.npz") as z:
            return dict(z)

    @classmethod
    def load(cls, folder: Path) -> "Build":
        return cls(True, "", json.loads((folder / "report.json").read_text("utf-8")), folder)


def build(source: str, out: Path, cancelled=lambda: False, imported: Path | None = None) -> Build:
    out.mkdir(parents=True, exist_ok=True)
    script = out / "model.py"
    script.write_text(source, "utf-8")
    # nothing from our environment (API keys above all) reaches the script
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP", "LD_LIBRARY_PATH") if k in os.environ}
    # the installed app has no Python next to it, so it starts itself, see unflat/desktop.py
    python = [sys.executable, "--sandbox"] if getattr(sys, "frozen", False) else [sys.executable, "-I", str(RUNNER)]
    proc = subprocess.Popen(
        [*python, str(script), str(out), *([str(imported)] if imported else [])],
        cwd=out, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW,
    )  # fmt: skip
    deadline = time.monotonic() + TIMEOUT_S
    while proc.poll() is None:
        if cancelled() or time.monotonic() > deadline:
            proc.kill()
            proc.wait()
            return Build(False, "cancelled" if cancelled() else f"The script ran longer than {TIMEOUT_S} s. Make it simpler.")
        time.sleep(0.05)
    try:
        report = json.loads((out / "report.json").read_text("utf-8"))
    except (OSError, ValueError):
        return Build(False, "The script crashed or used too much memory. Make it simpler.")
    if not report["ok"]:
        return Build(False, report["error"], report)
    return Build(True, "", report, out)
