"""Engine selection.

``P2P_ENGINE=mock``     always the mock.
``P2P_ENGINE=hunyuan``  (default) Hunyuan3D; falls back to the mock with a
                        reason the UI shows when it is not installed.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from .base import Engine
from .mock import MockEngine

log = logging.getLogger("photo2print")


@dataclass
class EngineChoice:
    engine: Engine
    requested: str
    fallback_reason: str | None = None


def load_engine() -> EngineChoice:
    requested = os.environ.get("P2P_ENGINE", "hunyuan").strip().lower()
    if requested == "mock":
        return EngineChoice(MockEngine(), requested)
    if requested != "hunyuan":
        log.warning("Unknown P2P_ENGINE=%r, using mock", requested)
        return EngineChoice(MockEngine(), requested, f"Unknown engine '{requested}'.")

    from . import hunyuan

    ok, reason = hunyuan.probe()
    if not ok:
        log.warning("%s Running the demo engine instead.", reason)
        return EngineChoice(MockEngine(), requested, reason)
    try:
        return EngineChoice(hunyuan.HunyuanEngine(), requested)
    except NotImplementedError:
        reason = "The Hunyuan3D engine is not implemented in this version yet."
        log.warning("%s Running the demo engine instead.", reason)
        return EngineChoice(MockEngine(), requested, reason)
    except Exception as exc:  # broken install: keep the app usable
        reason = f"Hunyuan3D failed to start: {exc}"
        log.exception("Hunyuan engine failed to start")
        return EngineChoice(MockEngine(), requested, reason)
