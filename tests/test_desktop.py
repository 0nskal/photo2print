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
