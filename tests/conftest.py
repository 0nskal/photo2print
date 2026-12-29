import io
import os
import tempfile
import time

# must be set before the backend is imported
os.environ["UNFLAT_DEMO_SECONDS"] = "0.1"
os.environ["UNFLAT_DATA_DIR"] = tempfile.mkdtemp(prefix="unflat-tests-")

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import keyring
from keyring.backend import KeyringBackend

from backend import config, sandbox
from backend.app import create_app
from backend.engines import ClaudeEngine, EngineChoice

class Vault(KeyringBackend):
    """A password store that forgets everything, so that tests never touch the real one."""

    priority = 1

    def __init__(self):
        super().__init__()
        self.kept = {}

    def get_password(self, service, username):
        return self.kept.get((service, username))

    def set_password(self, service, username, password):
        self.kept[service, username] = password

    def delete_password(self, service, username):
        self.kept.pop((service, username), None)


keyring.set_keyring(Vault())

BRACKET = """
title("Bracket")
wide = param("wide", 30, 20, 60, "Width")
part("Plate", box(wide, 20, 6), color="#3366cc")
part("Peg", cylinder(4, 14).translate([0, 0, 6]), color="#ffcc00")
step("Print it flat.")
need("M3 screw", 2)
"""


class Script:
    """Stands in for Claude: gives the prepared answers and remembers the questions."""

    def __init__(self, *answers):
        self.answers, self.asked, self.usage, self.closed = list(answers), [], {"input": 10, "output": 5}, False

    def __call__(self, system, effort, cancelled):
        self.system, self.effort, self.cancelled = system, effort, cancelled
        return self

    def ask(self, content, on_text):
        self.asked.append(content)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        on_text(answer)
        return answer

    def close(self):
        self.closed = True


def code(source, note="Here it is."):
    return f"{note}\n```python\n{source}\n```"


def engine_with(*answers):
    engine = ClaudeEngine("api")
    engine._chat = Script(*answers)
    return engine


@pytest.fixture()
def start(tmp_path, monkeypatch):
    """start(engine) -> a client with an empty data folder"""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    opened = []

    def go(engine):
        c = TestClient(create_app(EngineChoice(engine, engine.name)), base_url="http://127.0.0.1")
        c.__enter__()
        opened.append(c)
        return c

    yield go
    for c in opened:
        c.__exit__(None, None, None)


def finished(client, pid, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        p = client.get(f"/api/projects/{pid}").json()
        if not p["run"] or p["run"]["state"] == "error":
            return p
        time.sleep(0.05)
    raise AssertionError("still busy")


def png(size=(256, 256), color=(200, 90, 60), fmt="PNG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt)
    return buf.getvalue()


@pytest.fixture(scope="session")
def bracket(tmp_path_factory):
    built = sandbox.build(BRACKET, tmp_path_factory.mktemp("bracket"))
    assert built.ok, built.error
    return built
