"""Engine selection, from ``UNFLAT_ENGINE`` or ``--engine``.

``auto`` (default)  the Claude API when credentials are there, else the demo
``api``             the Claude API
``claude-code``     the Claude Code command line tool on this computer
``demo``            ready-made example, no Claude
"""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass

from .. import keys
from .base import Engine
from .claude import ClaudeEngine
from .demo import DemoEngine

log = logging.getLogger("unflat")
NAMES = ("auto", "api", "claude-code", "demo")


@dataclass
class EngineChoice:
    engine: Engine
    requested: str
    problem: str | None = None  # why the demo runs instead: "no_key" | "no_claude_code" | "unknown"


def _has_api_credentials() -> bool:
    """The SDK also reads sign-ins made with ``ant auth login``."""
    import anthropic

    if keys.stored():
        return True
    try:
        client = anthropic.Anthropic()
    except anthropic.AnthropicError:
        return False
    return bool(client.api_key or client.auth_token or getattr(client, "credentials", None))


def load_engine() -> EngineChoice:
    wanted = os.environ.get("UNFLAT_ENGINE", "auto").strip().lower()
    problem = None
    if wanted == "demo":
        return EngineChoice(DemoEngine(), wanted)
    if wanted == "claude-code":
        if shutil.which("claude"):
            return EngineChoice(ClaudeEngine("claude-code"), wanted)
        problem = "no_claude_code"
    elif wanted in ("auto", "api"):
        if _has_api_credentials():
            return EngineChoice(ClaudeEngine("api"), wanted)
        problem = "no_key"
    else:
        problem = "unknown"
    log.warning("Engine %r is not available (%s), running the demo.", wanted, problem)
    return EngineChoice(DemoEngine(), wanted, problem)
