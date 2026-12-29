"""The real engine: Claude Opus 5.6 looks, writes a script, compares, corrects.

The conversation is the same for both ways of reaching Claude:

* ``ApiChat``   the Claude API through the official SDK (needs an API account)
* ``CodeChat``  the Claude Code command line tool installed on this computer
"""

from __future__ import annotations

import base64
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Callable

from .. import keys, sandbox
from . import prompt
from .base import Cancelled, EngineError, Report, Result, Settings, Task

MODEL = os.environ.get("UNFLAT_MODEL", "claude-opus-5-6")
EFFORT = {"draft": "low", "standard": "medium", "fine": "high"}
MAX_REPAIRS = 3  # scripts in a row that may fail before we give up
CODE = re.compile(r"```(?:python|py)?[ \t]*\n(.*?)```", re.S)

OnText = Callable[[str], None]


def image_block(data: bytes, kind: str = "image/jpeg") -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": kind, "data": base64.b64encode(data).decode()}}


# -- ways to reach Claude -------------------------------------------------------------

class ApiChat:
    def __init__(self, system: str, effort: str, cancelled: Callable[[], bool]):
        import anthropic

        self._errors = anthropic
        self._client = anthropic.Anthropic(api_key=keys.stored())  # None: from the environment
        self._system, self._effort, self._cancelled = system, effort, cancelled
        self._messages: list[dict] = []
        self.usage = {"input": 0, "output": 0}

    def ask(self, content: list[dict], on_text: OnText) -> str:
        e = self._errors
        self._messages.append({"role": "user", "content": content})
        try:
            with self._client.beta.messages.stream(
                model=MODEL,
                max_tokens=64000,
                system=self._system,
                messages=self._messages,
                thinking={"type": "adaptive"},
                output_config={"effort": self._effort},
                cache_control={"type": "ephemeral"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                for event in stream:
                    if self._cancelled():
                        raise Cancelled()
                    if event.type == "text":
                        on_text(event.text)
                reply = stream.get_final_message()
        except e.AuthenticationError:
            raise EngineError("The Claude API did not accept the key.", "auth") from None
        except e.PermissionDeniedError as exc:
            raise EngineError(str(exc.message), "auth") from None
        except e.RateLimitError:
            raise EngineError("The Claude API limit is used up for now.", "rate_limit") from None
        except e.APIStatusError as exc:
            if "credit balance" in str(exc.message):
                raise EngineError("The Claude API account has no credit left.", "no_credit") from None
            raise EngineError(str(exc.message), "claude_error") from None
        except e.APIConnectionError:
            raise EngineError("No connection to the Claude API.", "offline") from None
        except TypeError as exc:  # the SDK found no credentials at all
            raise EngineError(str(exc), "auth") from None
        u = reply.usage
        self.usage["input"] += u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
        self.usage["output"] += u.output_tokens
        if reply.stop_reason == "refusal":
            raise EngineError("Claude declined to model this photo.", "refused")
        if reply.stop_reason == "max_tokens":
            raise EngineError("The script got too long. Try a lower quality.", "too_long")
        self._messages.append({"role": "assistant", "content": reply.content})
        return "".join(b.text for b in reply.content if b.type == "text")

    def close(self) -> None:
        self._client.close()


def try_key(key: str) -> None:
    """Costs nothing: asks the API about the model. EngineError when the key is no good."""
    import anthropic

    try:
        with anthropic.Anthropic(api_key=key, max_retries=1, timeout=20) as client:
            client.models.retrieve(MODEL)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        raise EngineError("The Claude API did not accept the key.", "auth") from None
    except anthropic.APIConnectionError:
        raise EngineError("No connection to the Claude API.", "offline") from None
    except anthropic.APIStatusError as exc:
        raise EngineError(str(exc.message), "claude_error") from None


class CodeChat:
    def __init__(self, system: str, effort: str, cancelled: Callable[[], bool]):
        self._cancelled = cancelled
        self.usage = {"input": 0, "output": 0}
        self._cwd = tempfile.mkdtemp(prefix="unflat-claude-")  # an empty folder: no project files, no tools
        self._proc = subprocess.Popen(
            [
                shutil.which("claude") or "claude", "-p", "--model", MODEL, "--effort", effort,
                "--input-format", "stream-json", "--output-format", "stream-json", "--include-partial-messages", "--verbose",
                "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
                "--no-session-persistence", "--system-prompt", system,
            ],
            cwd=self._cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8", creationflags=sandbox.NO_WINDOW,
        )  # fmt: skip
        self._lines: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for line in self._proc.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def ask(self, content: list[dict], on_text: OnText) -> str:
        try:
            self._proc.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n")
            self._proc.stdin.flush()
        except OSError:
            raise EngineError("Claude Code stopped unexpectedly.", "claude_error") from None
        while True:
            if self._cancelled():
                raise Cancelled()
            try:
                line = self._lines.get(timeout=0.2)
            except queue.Empty:
                continue
            if line is None:
                raise EngineError("Claude Code stopped unexpectedly.", "claude_error")
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("type") == "stream_event":
                delta = msg["event"].get("delta") or {}
                if delta.get("type") == "text_delta":
                    on_text(delta["text"])
            elif msg.get("type") == "result":
                return self._finish(msg)

    def _finish(self, msg: dict) -> str:
        u = msg.get("usage") or {}
        self.usage["input"] += sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        self.usage["output"] += u.get("output_tokens") or 0
        text = msg.get("result") or ""
        if msg.get("stop_reason") == "refusal":
            raise EngineError("Claude declined to model this photo.", "refused")
        if msg.get("is_error") or msg.get("subtype") != "success":
            low = text.lower()
            if "login" in low or "authenticat" in low or "api key" in low:
                raise EngineError(text, "auth")
            if "limit" in low:
                raise EngineError(text, "rate_limit")
            raise EngineError(text or "Claude Code reported an error.", "claude_error")
        return text

    def close(self) -> None:
        self._proc.kill()
        self._proc.wait()
        shutil.rmtree(self._cwd, ignore_errors=True)


# -- the loop ----------------------------------------------------------------------------

def split_answer(text: str) -> tuple[str, str | None]:
    """-> (note, script or None)"""
    found = CODE.findall(text)
    note = " ".join(text.split("```", 1)[0].split())
    return note[:400], max(found, key=len).strip() if found else None


class ClaudeEngine:
    def __init__(self, name: str):
        self.name = name  # "api" | "claude-code"
        self._chat = ApiChat if name == "api" else CodeChat

    def run(self, task: Task, report: Report, cancelled: Callable[[], bool]) -> Result:
        s: Settings = task.settings
        chat = self._chat(prompt.system(s), EFFORT[s.quality], cancelled)
        try:
            return self._loop(chat, task, report, cancelled)
        finally:
            chat.close()

    def _loop(self, chat, task: Task, report: Report, cancelled) -> Result:
        s = task.settings
        content = [image_block(p) for p in task.photos]
        if task.previous:
            script = (task.previous.dir / "model.py").read_text("utf-8")
            content.append(image_block(task.previous.sheet, "image/png"))
            content.append({"type": "text", "text": prompt.change(s, script, task.change, task.spots)})
        else:
            content.append({"type": "text", "text": prompt.first(s, len(task.photos))})

        checks = prompt.checks(s)
        best, version, repairs, done_checks = None, 0, 0, 0
        stage = "look"
        while True:
            answer = self._listen(chat, content, stage, done_checks, checks, report)
            note, script = split_answer(answer)
            if script is None:
                if best is None:
                    raise EngineError(note or "Claude sent no model.", "no_model")
                report({"stage": "check", "check": done_checks, "checks": checks, "note": note, "happy": True})
                break
            version += 1
            report({"stage": "build", "check": done_checks, "checks": checks})
            built = sandbox.build(script, task.dir / f"try{version}", cancelled, task.imported)
            if cancelled():
                raise Cancelled()
            if not built.ok:
                repairs += 1
                if repairs > MAX_REPAIRS:
                    if best:
                        break
                    raise EngineError(f"The model could not be built: {built.error}", "build_failed")
                stage, content = "fix", [{"type": "text", "text": prompt.failed(built.error)}]
                continue
            repairs, best = 0, built
            report({"stage": "build", "check": done_checks, "checks": checks, "note": note, "draft": built})
            # one extra look when the draft would not print
            broken = not prompt.printable(built.report)
            if done_checks >= checks + (1 if broken else 0):
                break
            done_checks += 1
            stage = "check"
            content = [
                image_block(built.sheet, "image/png"),
                {"type": "text", "text": prompt.check(built.report, max(0, checks - done_checks), s, len(task.photos))},
            ]
        return Result(best, dict(chat.usage))

    @staticmethod
    def _listen(chat, content, stage, check, checks, report) -> str:
        state = {"lines": 0, "code": False, "text": "", "t": 0.0}
        base = {"stage": stage, "check": check, "checks": checks}
        report(base)

        def on_text(chunk: str) -> None:
            state["text"] += chunk
            now = time.monotonic()
            if now - state["t"] < 0.15:
                return
            state["t"] = now
            head, fence, code = state["text"].partition("```")
            if fence:
                report({**base, "lines": code.count("\n")})

        return chat.ask(content, on_text)
