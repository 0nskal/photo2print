"""The conversation with Claude, with prepared answers in place of Claude."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from backend import engines
from backend.engines.base import EngineError, Settings, Task
from backend.engines.claude import ApiChat, split_answer
from tests.conftest import BRACKET, code, engine_with, png


def run(engine, tmp_path, **settings):
    events = []
    task = Task(photos=[png(fmt="JPEG")], settings=Settings(**settings), dir=tmp_path)
    return engine.run(task, events.append, lambda: False), events


def test_split_answer():
    assert split_answer("A cup.\n```python\nx = 1\n```") == ("A cup.", "x = 1")
    assert split_answer("Looks right.") == ("Looks right.", None)


def test_draft_asks_once(tmp_path):
    engine = engine_with(code(BRACKET))
    result, events = run(engine, tmp_path, quality="draft")
    assert result.build.ok and len(engine._chat.asked) == 1 and engine._chat.effort == "low" and engine._chat.closed
    assert [e["note"] for e in events if "note" in e] == ["Here it is."]


def test_standard_compares_with_the_photo_until_claude_is_happy(tmp_path):
    engine = engine_with(code(BRACKET), "It matches the photo.")
    result, events = run(engine, tmp_path)
    second = engine._chat.asked[1]
    assert result.build.report["title"] == "Bracket"
    assert second[0]["source"]["media_type"] == "image/png"  # the render goes back to Claude
    assert events[-1]["happy"]


def test_mistakes_go_back_to_claude(tmp_path):
    engine = engine_with(code("import os"), code(BRACKET))
    result, events = run(engine, tmp_path, quality="draft")
    assert result.build.ok and "import" in engine._chat.asked[1][0]["text"].lower()
    assert "fix" in [e["stage"] for e in events]


def test_gives_up_after_a_few_broken_scripts(tmp_path):
    with pytest.raises(EngineError) as e:
        run(engine_with(*[code("import os")] * 4), tmp_path)
    assert e.value.code == "build_failed"


def test_answer_without_a_model(tmp_path):
    with pytest.raises(EngineError) as e:
        run(engine_with("I cannot see any object."), tmp_path)
    assert e.value.code == "no_model"


def test_engine_choice(monkeypatch):
    for name, credentials, claude, expected in [
        ("auto", True, None, ("api", None)),
        ("auto", False, "/bin/claude", ("demo", "no_key")),  # a subscription is never used without being asked for
        ("claude-code", False, "/bin/claude", ("claude-code", None)),
        ("claude-code", True, None, ("demo", "no_claude_code")),
        ("demo", True, None, ("demo", None)),
        ("magic", True, None, ("demo", "unknown")),
    ]:
        monkeypatch.setenv("UNFLAT_ENGINE", name)
        monkeypatch.setattr(engines, "_has_api_credentials", lambda c=credentials: c)
        monkeypatch.setattr(engines.shutil, "which", lambda _, c=claude: c)
        choice = engines.load_engine()
        assert (choice.engine.name, choice.problem) == expected


# -- the real SDK against a tiny local server ----------------------------------------

@pytest.fixture()
def api(monkeypatch):
    class Handler(BaseHTTPRequestHandler):
        status, stop, seen = 200, "end_turn", []

        def do_POST(self):
            Handler.seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            if self.status != 200:
                body = json.dumps({"type": "error", "error": {"type": "authentication_error", "message": "bad key"}}).encode()
                self.send_response(self.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            usage = {"input_tokens": 7, "output_tokens": 1}
            for e in [
                {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": "x", "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage}},
                {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hel"}},
                {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "lo"}},
                {"type": "content_block_stop", "index": 0},
                {"type": "message_delta", "delta": {"stop_reason": self.stop, "stop_sequence": None}, "usage": {"output_tokens": 9}},
                {"type": "message_stop"},
            ]:
                self.wfile.write(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode())

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    yield Handler
    server.shutdown()


def test_api_chat_streams_and_keeps_the_conversation(api):
    chat, heard = ApiChat("system", "medium", lambda: False), []
    assert chat.ask([{"type": "text", "text": "Hi"}], heard.append) == "Hello"
    chat.ask([{"type": "text", "text": "Again"}], heard.append)
    chat.close()
    first, second = api.seen
    assert heard[:2] == ["Hel", "lo"]
    assert first["model"] == "claude-opus-5-6" and first["output_config"] == {"effort": "medium"} and first["stream"]
    assert [m["role"] for m in second["messages"]] == ["user", "assistant", "user"]
    assert chat.usage == {"input": 14, "output": 18}


@pytest.mark.parametrize("change, code_", [({"status": 401}, "auth"), ({"stop": "refusal"}, "refused"), ({"stop": "max_tokens"}, "too_long")])
def test_api_chat_errors(api, change, code_):
    for k, v in change.items():
        setattr(api, k, v)
    with pytest.raises(EngineError) as e:
        ApiChat("system", "low", lambda: False).ask([{"type": "text", "text": "Hi"}], lambda _: None)
    assert e.value.code == code_
