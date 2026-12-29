"""The key from the settings window, and the update button."""
import pytest

from backend import app as app_module
from backend import engines, keys
from backend.app import create_app
from backend.engines import DemoEngine
from backend.engines.base import EngineError
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setenv("UNFLAT_ENGINE", "auto")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    keys.forget()
    yield
    keys.forget()


def test_key_switches_from_the_demo_to_claude(start, monkeypatch):
    c = start(DemoEngine())
    monkeypatch.setattr(app_module, "try_key", lambda key: None)
    r = c.post("/api/key", json={"key": " sk-test-123 "})
    assert r.json()["engine"] == "api" and r.json()["own_key"]
    assert "sk-test-123" not in r.text + c.get("/api/state").text
    assert keys.stored() == "sk-test-123"
    assert engines.ClaudeEngine("api")._chat("s", "low", lambda: False)._client.api_key == "sk-test-123"
    assert c.delete("/api/key").json()["own_key"] is False and keys.stored() is None


def test_bad_key_is_not_kept(start, monkeypatch):
    def refuse(key):
        raise EngineError("no", "auth")

    monkeypatch.setattr(app_module, "try_key", refuse)
    c = start(DemoEngine())
    assert c.post("/api/key", json={"key": "sk-wrong"}).json()["code"] == "auth"
    assert c.post("/api/key", json={"key": ""}).json()["code"] == "nothing_given"
    assert keys.stored() is None


def test_update_button_restarts_only_when_there_is_something_new():
    class Waiting:
        ready = None

    updates, calls = Waiting(), []
    with TestClient(create_app(updates=updates, restart=lambda: calls.append(1)), base_url="http://127.0.0.1") as c:
        assert c.post("/api/update").status_code == 404
        updates.ready = "9.9.9"
        assert c.get("/api/state").json()["update"] == "9.9.9"
        assert c.post("/api/update").status_code == 200
        import time

        time.sleep(0.6)
    assert calls == [1]


def test_a_release_holds_only_its_own_version(tmp_path):
    import importlib.util
    import json
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("publish", Path(__file__).parent.parent / "packaging" / "publish.py")
    publish = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(publish)
    asset = lambda v, kind: {"Version": v, "Type": kind, "FileName": f"Unflat-{v}-{kind.lower()}.nupkg"}  # noqa: E731
    (tmp_path / "releases.win.json").write_text(json.dumps({"Assets": [asset("0.3.0", "Full"), asset("0.3.0", "Delta"), asset("0.2.0", "Full")]}))
    names = ["Unflat-0.3.0-full.nupkg", "Unflat-0.3.0-delta.nupkg", "Unflat-win-Setup.exe", "Unflat-win-Portable.zip"]
    (tmp_path / "assets.win.json").write_text(json.dumps([{"RelativeFileName": n, "Type": "x"} for n in names]))
    assert sorted(f.name for f in publish.files(tmp_path, "0.3.0")) == sorted([*names[:3], "releases.win.json"])
    assert {a["Version"] for a in json.loads((tmp_path / "releases.win.json").read_text())["Assets"]} == {"0.3.0"}
